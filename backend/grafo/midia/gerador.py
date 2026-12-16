"""Geração de imagens (Imagen) e vídeos (Veo) pelo Google GenAI."""

from dataclasses import dataclass

from google import genai
from google.genai import types

MODELO_IMAGEM = "imagen-4.0-fast-generate-001"
MODELO_VIDEO = "veo-3.1-fast-generate-preview"
PROPORCOES = ("1:1", "16:9", "9:16", "4:3", "3:4")


@dataclass
class EstadoVideo:
    pronto: bool
    conteudo: bytes | None = None
    erro: str | None = None


class GeradorGoogle:
    def __init__(self, api_key: str):
        self.cliente = genai.Client(api_key=api_key)

    async def imagem(self, prompt: str, proporcao: str) -> bytes:
        resposta = await self.cliente.aio.models.generate_images(model=MODELO_IMAGEM, prompt=prompt, config=types.GenerateImagesConfig(number_of_images=1, aspect_ratio=proporcao))
        if not resposta.generated_images:
            raise RuntimeError("O modelo não devolveu imagem (o prompt pode ter sido bloqueado pelo filtro de segurança).")
        return resposta.generated_images[0].image.image_bytes

    async def iniciar_video(self, prompt: str, proporcao: str) -> str:
        operacao = await self.cliente.aio.models.generate_videos(model=MODELO_VIDEO, prompt=prompt, config=types.GenerateVideosConfig(aspect_ratio=proporcao))
        return operacao.name

    async def estado_video(self, operacao: str) -> EstadoVideo:
        atual = await self.cliente.aio.operations.get(types.GenerateVideosOperation(name=operacao))
        if not atual.done:
            return EstadoVideo(pronto=False)
        if atual.error:
            return EstadoVideo(pronto=True, erro=str(atual.error.get("message", atual.error)))
        videos = atual.response.generated_videos if atual.response else None
        if not videos:
            return EstadoVideo(pronto=True, erro="O modelo não devolveu vídeo (o prompt pode ter sido bloqueado pelo filtro de segurança).")
        conteudo = await self.cliente.aio.files.download(file=videos[0].video)
        return EstadoVideo(pronto=True, conteudo=conteudo)
