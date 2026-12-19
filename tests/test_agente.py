import hashlib
import hmac
import json

from app import conversa, crm
from tests.conftest import payload_mensagem


def test_verificacao_webhook(cliente):
    r = cliente.get("/webhook", params={
        "hub.mode": "subscribe", "hub.verify_token": "token-de-teste",
        "hub.challenge": "1234"})
    assert r.status_code == 200
    assert r.text == "1234"
    r = cliente.get("/webhook", params={
        "hub.mode": "subscribe", "hub.verify_token": "errado",
        "hub.challenge": "1234"})
    assert r.status_code == 403


def test_assinatura_valida_e_invalida(cliente, monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "segredo-de-teste")
    corpo = json.dumps(payload_mensagem()).encode()
    assinatura = "sha256=" + hmac.new(
        b"segredo-de-teste", corpo, hashlib.sha256).hexdigest()
    r = cliente.post("/webhook", content=corpo, headers={
        "Content-Type": "application/json",
        "X-Hub-Signature-256": assinatura})
    assert r.status_code == 200
    r = cliente.post("/webhook", content=corpo, headers={
        "Content-Type": "application/json",
        "X-Hub-Signature-256": "sha256=errada"})
    assert r.status_code == 403


def test_mensagem_duplicada_ignorada(cliente):
    payload = payload_mensagem(texto="Oi, quero emagrecer")
    assert cliente.post("/webhook", json=payload).status_code == 200
    assert cliente.post("/webhook", json=payload).status_code == 200
    historico = conversa.historico("5561999999999")
    usuarios = [m for m in historico if m["papel"] == "usuario"]
    assert len(usuarios) == 1


def test_payload_status_ignorado(cliente):
    payload = {"entry": [{"changes": [{"value": {"statuses": [
        {"id": "wamid.1", "status": "read"}]}}]}]}
    r = cliente.post("/webhook", json=payload)
    assert r.status_code == 200
    assert conversa.historico("5561999999999") == []


def test_lead_sem_duplicar():
    crm.registrar_lead("5561911111111", nome="Maria")
    lead = crm.registrar_lead("5561911111111", objetivo="emagrecimento")
    assert lead["nome"] == "Maria"
    assert lead["objetivo"] == "emagrecimento"
    conn = crm._conn()
    total = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
    assert total == 1


def test_agendamento_ocupado_recusado():
    horario = crm.consultar_horarios()[0]
    assert crm.agendar("5561911111111", horario)["status"] == "agendado"
    assert horario not in crm.consultar_horarios()
    assert crm.agendar("5561922222222", horario)["status"] == "recusado"
    assert crm.agendar("5561922222222", "dom 23:59")["status"] == "recusado"


def test_modo_humano_nao_responde(cliente):
    crm.transferir_humano("5561933333333", "pediu humano")
    r = cliente.post("/webhook", json=payload_mensagem(
        telefone="5561933333333", texto="Oi?", mensagem_id="wamid.h1"))
    assert r.status_code == 200
    historico = conversa.historico("5561933333333")
    assert [m["papel"] for m in historico] == ["usuario"]
    contatos = cliente.get("/contatos", params={"modo": "humano"}).json()
    assert any(c["telefone"] == "5561933333333" for c in contatos["contatos"])
    r = cliente.post("/contatos/5561933333333/reativar")
    assert r.json()["modo"] == "bot"


def test_audio_sem_texto_vazio(cliente):
    r = cliente.post("/webhook", json=payload_mensagem(
        telefone="5561944444444", mensagem_id="wamid.a1", tipo="audio"))
    assert r.status_code == 200
    historico = conversa.historico("5561944444444")
    assert historico
    assert all(m["texto"].strip() for m in historico)
    assert historico[0]["texto"] == "[áudio recebido]"


def test_mock_horarios_e_aviso_privacidade(cliente):
    r = cliente.post("/teste", json={
        "telefone": "5561955555555", "texto": "Quais horários vocês têm?"})
    resposta = r.json()["resposta"]
    for horario in crm.consultar_horarios():
        assert horario in resposta
    assert "LGPD" in resposta  # aviso na primeira mensagem
    r = cliente.post("/teste", json={
        "telefone": "5561955555555", "texto": "Obrigada"})
    assert "LGPD" not in r.json()["resposta"]


def test_todas_as_mensagens_do_payload(cliente):
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"from": "5561966666666", "id": "wamid.m1", "type": "text",
         "text": {"body": "Oi"}},
        {"from": "5561977777777", "id": "wamid.m2", "type": "text",
         "text": {"body": "Olá"}},
    ]}}]}]}
    assert cliente.post("/webhook", json=payload).status_code == 200
    assert conversa.historico("5561966666666")
    assert conversa.historico("5561977777777")
