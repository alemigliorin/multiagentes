"""Transcrição de vídeos e áudios de criadores pela OpenAI. O arquivo não é guardado: só o texto."""

from openai import AsyncOpenAI

from config.settings import settings

MODELO_TRANSCRICAO = "gpt-4o-mini-transcribe"
LIMITE_ARQUIVO = 25 * 1024 * 1024  # limite da API de transcrição
EXTENSOES = (".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".ogg", ".wav", ".webm")


class TranscritorOpenAI:
    def __init__(self):
        self.cliente = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    async def transcrever(self, nome: str, conteudo: bytes) -> str:
        resposta = await self.cliente.audio.transcriptions.create(model=MODELO_TRANSCRICAO, file=(nome, conteudo))
        return resposta.text.strip()
