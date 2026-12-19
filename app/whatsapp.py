"""Envio de mensagens pelo WhatsApp (Graph API da Meta).

Sem WHATSAPP_TOKEN ou WHATSAPP_PHONE_NUMBER_ID, modo mock:
só loga a mensagem e devolve None, sem rede e sem custo.
"""
import logging
import os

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
