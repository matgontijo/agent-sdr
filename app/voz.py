"""Síntese de voz (ElevenLabs), preparada e em mock.

Sem ELEVENLABS_API_KEY, devolve None (o agente responde só texto).
Só é chamada quando a mensagem recebida foi de áudio.
"""
import os


async def gerar_audio(texto: str) -> bytes | None:
    chave = os.getenv("ELEVENLABS_API_KEY", "").strip()
    voz_id = os.getenv("ELEVENLABS_VOICE_ID", "").strip()
    if not chave or not voz_id:
        return None  # mock: sem voz, sem custo

    # --- Caminho real (só executa com chave configurada) ---
    import httpx

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voz_id}",
            headers={"xi-api-key": chave, "Content-Type": "application/json"},
            json={"text": texto, "model_id": "eleven_multilingual_v2"},
        )
    resp.raise_for_status()
    return resp.content
