"""Laço de tool calls: confirmação só com sucesso de agendar.

Mock do httpx.AsyncClient: nenhuma rede, nenhuma chave real.
"""
import asyncio
import json

import httpx

from app import crm, llm


class _RespostaFake:
    def __init__(self, mensagem):
        self._mensagem = mensagem

    def raise_for_status(self):
        pass

    def json(self):
        return {"choices": [{"message": self._mensagem}]}


def _cliente_fake(monkeypatch, mensagens_modelo):
    fila = list(mensagens_modelo)

    class ClienteFake:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            return _RespostaFake(fila.pop(0))

    monkeypatch.setattr(httpx, "AsyncClient", ClienteFake)
    monkeypatch.setenv("MODEL_API_KEY", "chave-de-teste")


def _chamada_agendar(horario):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [{
            "id": "call-1",
            "type": "function",
            "function": {
                "name": "agendar",
                "arguments": json.dumps({"horario": horario}),
            },
        }],
    }


def _responder(texto_usuario, telefone):
    historico = [{"papel": "usuario", "texto": texto_usuario}]
    return asyncio.run(llm.responder(historico, telefone))


def test_agendar_resultado_estruturado():
    horario = crm.consultar_horarios()[0]
    ok = crm.agendar("5561911111111", horario)
    assert ok["sucesso"] is True
    assert ok["motivo"]
    falha = crm.agendar("5561922222222", horario)
    assert falha["sucesso"] is False
    assert falha["motivo"]
    assert horario not in falha["horarios_livres"]


def test_agendar_falha_nao_gera_confirmacao(monkeypatch):
    # qua 16:00 já ocupado por outra pessoa (cenário do bug real).
    assert crm.agendar("5561900000000", "qua 16:00")["sucesso"] is True

    chamadas_crm = []
    agendar_real = crm.agendar
    monkeypatch.setattr(
        crm, "agendar",
        lambda tel, hor: chamadas_crm.append((tel, hor)) or agendar_real(tel, hor),
    )
    _cliente_fake(monkeypatch, [
        _chamada_agendar("qua 16:00"),
        # Modelo tenta confirmar mesmo sem sucesso: deve ser barrado.
        {"role": "assistant",
         "content": "Pronto! Sua avaliação está agendada para qua 16:00."},
    ])

    resposta = _responder("quero quarta", "5561933333333")

    # Horário fora da lista livre: crm.agendar nem foi chamado.
    assert chamadas_crm == []
    assert "agendada para qua 16:00" not in resposta
    assert "não ficou agendado" in resposta
    for horario in crm.consultar_horarios():
        assert horario in resposta
    assert crm.agendamento_do_telefone("5561933333333") is None


def test_confirmacao_sem_chamar_agendar_e_barrada(monkeypatch):
    _cliente_fake(monkeypatch, [
        {"role": "assistant",
         "content": "Pronto, Matheus! Sua avaliação está agendada "
                    "para qua 16:00 com a Dra. Emanuela."},
    ])
    resposta = _responder("quero", "5561944444444")
    assert "está agendada" not in resposta
    assert "Ainda não confirmei" in resposta
    assert crm.agendamento_do_telefone("5561944444444") is None


def test_agendar_sucesso_confirma(monkeypatch):
    _cliente_fake(monkeypatch, [
        _chamada_agendar("qua 16:00"),
        {"role": "assistant",
         "content": "Pronto! Sua avaliação está agendada para qua 16:00."},
    ])
    resposta = _responder("quero quarta", "5561955555555")
    assert "está agendada para qua 16:00" in resposta
    agendamento = crm.agendamento_do_telefone("5561955555555")
    assert agendamento["horario"] == "qua 16:00"
