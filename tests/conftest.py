import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def ambiente_mock(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTE_SDR_DB", str(tmp_path / "teste.db"))
    for var in ("MODEL_API_KEY", "ELEVENLABS_API_KEY", "WHATSAPP_APP_SECRET",
                "WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID",
                "MOCK_HORARIOS",
                "HUMANIZAR_ESPERA_POR_CARACTERE",
                "HUMANIZAR_ESPERA_MINIMA", "HUMANIZAR_ESPERA_MAXIMA",
                "HUMANIZAR_PAUSA_ENTRE_MENSAGENS"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "token-de-teste")
    monkeypatch.setenv("HUMANIZAR_ESPERA", "0")  # teste não dorme
    yield


@pytest.fixture()
def cliente():
    from app.main import app
    return TestClient(app)


def payload_mensagem(telefone="5561999999999", texto="Oi", mensagem_id="wamid.1",
                     tipo="text"):
    if tipo == "audio":
        mensagem = {"from": telefone, "id": mensagem_id, "type": "audio",
                    "audio": {"id": "media-123"}}
    else:
        mensagem = {"from": telefone, "id": mensagem_id, "type": "text",
                    "text": {"body": texto}}
    return {"entry": [{"changes": [{"value": {"messages": [mensagem]}}]}]}
