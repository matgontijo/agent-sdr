"""Humanização: divisão, espera, nome do perfil e digitando em mock."""
import asyncio

import httpx
import pytest

from app import conversa, llm, whatsapp
from tests.conftest import payload_mensagem


def test_resposta_curta_vai_inteira():
    assert whatsapp.dividir_mensagens("Oi! Tudo bem?") == ["Oi! Tudo bem?"]
    assert whatsapp.dividir_mensagens("") == []


def test_resposta_longa_quebra_em_ate_tres():
    texto = "\n\n".join(f"Parágrafo {i} " + "x" * 200 for i in range(6))
    partes = whatsapp.dividir_mensagens(texto)
    assert 1 < len(partes) <= 3
    assert "Parágrafo 0" in partes[0]
    assert "Parágrafo 5" in partes[-1]


def test_espera_proporcional_com_teto(monkeypatch):
    monkeypatch.setenv("HUMANIZAR_ESPERA", "1")
    assert whatsapp.calcular_espera("oi") == 1.0  # mínima
    assert whatsapp.calcular_espera("x" * 100) == pytest.approx(4.0)
    assert whatsapp.calcular_espera("x" * 10000) == 6.0  # máxima


def test_espera_desligada_nao_dorme(monkeypatch):
    monkeypatch.setenv("HUMANIZAR_ESPERA", "0")
    assert whatsapp.calcular_espera("x" * 500) == 0.0


def test_envio_humanizado_sem_dormir_de_verdade(monkeypatch):
    esperas = []
    enviadas = []

    async def dormir(segundos):
        esperas.append(segundos)

    async def enviar_falso(telefone, texto):
        enviadas.append(texto)

    monkeypatch.setattr(whatsapp, "enviar_texto", enviar_falso)
    monkeypatch.setenv("HUMANIZAR_ESPERA", "1")
    texto = "\n\n".join("Frase longa " + "y" * 200 for _ in range(3))
    partes = asyncio.run(whatsapp.enviar_resposta_humanizada(
        "5561999999999", texto, "wamid.9", dormir=dormir))
    assert enviadas == partes
    assert len(partes) == 3
    assert esperas and all(e > 0 for e in esperas)


def test_digitando_mock_nao_chama_rede(monkeypatch):
    def cliente_proibido(*a, **k):
        raise AssertionError("mock não pode chamar rede")

    monkeypatch.setattr(httpx, "AsyncClient", cliente_proibido)
    assert asyncio.run(
        whatsapp.marcar_digitando("5561999999999", "wamid.1")) is None


def test_nome_do_perfil_aproveitado(cliente, monkeypatch):
    capturado = {}
    responder_original = llm.responder

    async def responder_espiando(historico, telefone="", nome=""):
        capturado["nome"] = nome
        return await responder_original(historico, telefone, nome=nome)

    monkeypatch.setattr(llm, "responder", responder_espiando)
    payload = payload_mensagem(texto="Oi", mensagem_id="wamid.nome")
    payload["entry"][0]["changes"][0]["value"]["contacts"] = [
        {"wa_id": "5561999999999", "profile": {"name": "Maria Clara"}}]
    resp = cliente.post("/webhook", json=payload)
    assert resp.status_code == 200
    assert capturado["nome"] == "Maria Clara"
    assert conversa.nome_contato("5561999999999") == "Maria Clara"
    historico = conversa.historico("5561999999999")
    assert any("Maria" in m["texto"] for m in historico
               if m["papel"] == "assistente")
