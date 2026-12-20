import asyncio
import logging

import httpx
import pytest

from app import conversa, whatsapp
from tests.conftest import payload_mensagem


class RespostaFake:
    status_code = 200
    text = ""

    def raise_for_status(self):
        pass

    def json(self):
        return {"messages": [{"id": "wamid.enviada"}]}


def cliente_fake(chamadas, erro=None):
    class ClienteFake:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            chamadas.append({"url": url, "headers": headers, "json": json})
            if erro:
                raise erro
            return RespostaFake()

    return ClienteFake


def test_envio_payload_certo(monkeypatch):
    monkeypatch.setenv("WHATSAPP_TOKEN", "token-de-teste")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456")
    chamadas = []
    monkeypatch.setattr(whatsapp.httpx, "AsyncClient",
                        cliente_fake(chamadas))

    resultado = asyncio.run(whatsapp.enviar_texto("5561999999999", "Olá!"))

    assert resultado == {"messages": [{"id": "wamid.enviada"}]}
    assert len(chamadas) == 1
    chamada = chamadas[0]
    assert chamada["url"] == (
        "https://graph.facebook.com/v25.0/123456/messages")
    assert chamada["headers"]["Authorization"] == "Bearer token-de-teste"
    assert chamada["json"] == {
        "messaging_product": "whatsapp",
        "to": "5561999999999",
        "type": "text",
        "text": {"body": "Olá!"},
    }


def test_sem_token_nao_chama_rede(monkeypatch):
    def nao_pode_chamar(*args, **kwargs):
        raise AssertionError("rede não deveria ser chamada em modo mock")

    monkeypatch.setattr(whatsapp.httpx, "AsyncClient", nao_pode_chamar)
    assert asyncio.run(whatsapp.enviar_texto("5561999999999", "Oi")) is None


def test_erro_de_envio_nao_quebra_webhook(cliente, monkeypatch):
    monkeypatch.setenv("WHATSAPP_TOKEN", "token-de-teste")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456")
    chamadas = []
    monkeypatch.setattr(
        whatsapp.httpx, "AsyncClient",
        cliente_fake(chamadas, erro=RuntimeError("Graph API fora do ar")))

    r = cliente.post("/webhook", json=payload_mensagem(
        telefone="5561988888888", texto="Oi", mensagem_id="wamid.erro1"))

    assert r.status_code == 200
    # 1x "digitando" (falha ignorada) + 1x envio do texto (falha logada)
    assert len(chamadas) == 2
    assert chamadas[0]["json"].get("typing_indicator") == {"type": "text"}
    assert chamadas[1]["json"].get("type") == "text"
    historico = conversa.historico("5561988888888")
    assert [m["papel"] for m in historico] == ["usuario", "assistente"]


def test_normaliza_br_sem_nove():
    assert whatsapp.normalizar_telefone("556195630090") == "5561995630090"
    assert whatsapp.normalizar_telefone("551187654321") == "5511987654321"


def test_normaliza_br_com_nove_intacto():
    assert whatsapp.normalizar_telefone("5561995630090") == "5561995630090"


def test_normaliza_estrangeiro_e_fixo_intactos():
    assert whatsapp.normalizar_telefone("15556567265") == "15556567265"
    # fixo BR (dígito após DDD 2-5) não ganha 9
    assert whatsapp.normalizar_telefone("556132210000") == "556132210000"


def test_envio_usa_numero_normalizado(monkeypatch):
    monkeypatch.setenv("WHATSAPP_TOKEN", "token-de-teste")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456")
    chamadas = []
    monkeypatch.setattr(whatsapp.httpx, "AsyncClient",
                        cliente_fake(chamadas))
    asyncio.run(whatsapp.enviar_texto("556195630090", "Oi"))
    assert chamadas[0]["json"]["to"] == "5561995630090"


def test_erro_http_loga_corpo(monkeypatch, caplog):
    monkeypatch.setenv("WHATSAPP_TOKEN", "token-de-teste")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456")

    class RespostaErro:
        status_code = 400
        text = '{"error":{"message":"Recipient phone number not allowed"}}'

        def raise_for_status(self):
            raise httpx.HTTPStatusError(
                "400", request=None, response=None)

    class ClienteErro:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            return RespostaErro()

    monkeypatch.setattr(whatsapp.httpx, "AsyncClient", ClienteErro)
    with caplog.at_level(logging.ERROR, logger="agente-sdr"):
        with pytest.raises(httpx.HTTPStatusError):
            asyncio.run(whatsapp.enviar_texto("5561995630090", "Oi"))
    assert "400" in caplog.text
    assert "Recipient phone number not allowed" in caplog.text
    assert "token-de-teste" not in caplog.text
