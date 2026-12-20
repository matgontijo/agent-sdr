"""Envio de mensagens pelo WhatsApp (Graph API da Meta).

Sem WHATSAPP_TOKEN ou WHATSAPP_PHONE_NUMBER_ID, modo mock:
só loga a mensagem e devolve None, sem rede e sem custo.
"""
import asyncio
import logging
import os
import re

import httpx

logger = logging.getLogger("agente-sdr")


def normalizar_telefone(telefone: str) -> str:
    """Insere o 9 em celular brasileiro que veio sem ele.

    A Meta entrega alguns números BR sem o 9 (ex.: 556195630090),
    mas o envio exige o formato completo (5561995630090).
    Só mexe em: começa com 55, 12 dígitos, dígito após o DDD entre 6 e 9.
    Número já com 13 dígitos ou de outro país fica intacto.
    """
    digitos = "".join(c for c in telefone if c.isdigit())
    if (len(digitos) == 12 and digitos.startswith("55")
            and digitos[4] in "6789"):
        return digitos[:4] + "9" + digitos[4:]
    return digitos or telefone


async def enviar_texto(telefone: str, texto: str) -> dict | None:
    """Envia texto para o telefone. Mock devolve None."""
    token = os.getenv("WHATSAPP_TOKEN", "").strip()
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    destino = normalizar_telefone(telefone)
    if not token or not phone_number_id:
        logger.info("mock WhatsApp -> %s: %s", destino, texto)
        return None

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"https://graph.facebook.com/v25.0/{phone_number_id}/messages",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={
                "messaging_product": "whatsapp",
                "to": destino,
                "type": "text",
                "text": {"body": texto},
            },
        )
    if resp.status_code >= 400:
        # Loga o corpo do erro da Meta (sem o token) para diagnosticar.
        logger.error("Graph API %s ao enviar para %s: %s",
                     resp.status_code, destino, resp.text)
    resp.raise_for_status()
    return resp.json()


def dividir_mensagens(texto: str, limite: int = 350,
                      maximo: int = 3) -> list[str]:
    """Quebra resposta longa em até `maximo` mensagens curtas e naturais.

    Divide por parágrafos e, se precisar, por frases. Resposta curta
    vai inteira, numa mensagem só.
    """
    texto = (texto or "").strip()
    if not texto:
        return []
    if len(texto) <= limite:
        return [texto]
    pedacos: list[str] = []
    for paragrafo in re.split(r"\n\s*\n", texto):
        paragrafo = paragrafo.strip()
        if not paragrafo:
            continue
        if len(paragrafo) <= limite:
            pedacos.append(paragrafo)
            continue
        atual = ""
        for frase in re.split(r"(?<=[.!?])\s+", paragrafo):
            if atual and len(atual) + 1 + len(frase) > limite:
                pedacos.append(atual)
                atual = frase
            else:
                atual = f"{atual} {frase}".strip()
        if atual:
            pedacos.append(atual)
    if len(pedacos) <= maximo:
        return pedacos
    # Junta o excedente na última parte para não passar do máximo.
    return pedacos[:maximo - 1] + ["\n\n".join(pedacos[maximo - 1:])]


def _env_float(nome: str, padrao: float) -> float:
    try:
        return float(os.getenv(nome, "").replace(",", "."))
    except ValueError:
        return padrao


def calcular_espera(texto: str) -> float:
    """Espera 'digitando' proporcional ao tamanho da resposta.

    Configurável: HUMANIZAR_ESPERA_POR_CARACTERE (padrão 0,04s),
    HUMANIZAR_ESPERA_MINIMA (1s) e HUMANIZAR_ESPERA_MAXIMA (6s).
    HUMANIZAR_ESPERA=0 desliga (testes/mock não dormem de verdade).
    """
    if os.getenv("HUMANIZAR_ESPERA", "").strip() == "0":
        return 0.0
    por_caractere = _env_float("HUMANIZAR_ESPERA_POR_CARACTERE", 0.04)
    minima = _env_float("HUMANIZAR_ESPERA_MINIMA", 1.0)
    maxima = _env_float("HUMANIZAR_ESPERA_MAXIMA", 6.0)
    return max(minima, min(maxima, len(texto or "") * por_caractere))


async def marcar_digitando(telefone: str, mensagem_id: str = "") -> dict | None:
    """Marca a mensagem como lida e mostra 'digitando...' (Graph API).

    Sem token/id ou sem mensagem_id, mock: só loga, sem rede.
    Falha aqui nunca derruba o envio da resposta.
    """
    token = os.getenv("WHATSAPP_TOKEN", "").strip()
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    if not token or not phone_number_id or not mensagem_id:
        logger.info("mock digitando -> %s", normalizar_telefone(telefone))
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"https://graph.facebook.com/v25.0/{phone_number_id}/messages",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={
                    "messaging_product": "whatsapp",
                    "status": "read",
                    "message_id": mensagem_id,
                    "typing_indicator": {"type": "text"},
                },
            )
        if resp.status_code >= 400:
            logger.warning("Graph API %s ao marcar digitando: %s",
                           resp.status_code, resp.text)
            return None
        return resp.json()
    except Exception:
        logger.exception("falha ao marcar digitando para %s", telefone)
        return None


async def enviar_resposta_humanizada(telefone: str, texto: str,
                                     mensagem_id: str = "",
                                     dormir=asyncio.sleep) -> list[str]:
    """Envia como pessoa: digitando, espera curta e mensagens quebradas."""
    partes = dividir_mensagens(texto)
    for i, parte in enumerate(partes):
        await marcar_digitando(telefone, mensagem_id)
        espera = calcular_espera(parte)
        if espera > 0:
            await dormir(espera)
        await enviar_texto(telefone, parte)
        if i < len(partes) - 1:
            pausa = _env_float("HUMANIZAR_PAUSA_ENTRE_MENSAGENS", 0.8)
            if os.getenv("HUMANIZAR_ESPERA", "").strip() == "0":
                pausa = 0.0
            if pausa > 0:
                await dormir(pausa)
    return partes
