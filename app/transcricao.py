"""Transcrição de áudio recebido no WhatsApp.

Mock: devolve "[áudio recebido]", sem rede e sem custo.
TODO (real): baixar a mídia pela Graph API com WHATSAPP_TOKEN e
transcrever com o modelo muse-voice-transcribe na Model API da Meta.
"""
import os


async def transcrever(media_id: str) -> str:
    if not os.getenv("MODEL_API_KEY", "").strip():
        return "[áudio recebido]"
    # TODO: baixar mídia (Graph API) + muse-voice-transcribe.
    return "[áudio recebido]"
