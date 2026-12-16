import uuid

from langchain.tools import ToolRuntime, tool

from grafo.contexto import Contexto
from grafo.midia.gerador import PROPORCOES

SEM_CHAVE = "A geração de imagens e vídeos está indisponível: falta configurar GOOGLE_API_KEY no servidor."
SEM_LOGIN = "A geração de mídia exige uma sessão autenticada."


def _caminho(usuario_id: str, extensao: str) -> str:
    return f"{usuario_id}/{uuid.uuid4()}.{extensao}"


def ferramentas_midia(midias, armazem, gerador) -> list:
    def _indisponivel(runtime) -> str | None:
        if gerador is None:
            return SEM_CHAVE
        if not runtime.context.token:
            return SEM_LOGIN
        return None

    async def _link(runtime, caminho: str) -> str:
        return (await armazem.links(runtime.context.token, [caminho]))[caminho]

    @tool
    async def gerar_imagem(prompt: str, runtime: ToolRuntime[Contexto], proporcao: str = "1:1") -> str:
        """Gera uma imagem a partir de um prompt detalhado em inglês. proporcao: 1:1, 16:9, 9:16, 4:3 ou 3:4. Devolve o Markdown da imagem."""
        if motivo := _indisponivel(runtime):
            return motivo
        if proporcao not in PROPORCOES:
            return f"Proporção inválida. Use uma de: {', '.join(PROPORCOES)}."
        usuario = runtime.context.usuario_id
        try:
            conteudo = await gerador.imagem(prompt, proporcao)
            caminho = _caminho(usuario, "png")
            await armazem.enviar(runtime.context.token, caminho, conteudo, "image/png")
        except Exception as e:
            return f"Não foi possível gerar a imagem: {e}"
        await midias.criar(usuario, "imagem", prompt, "pronta", caminho=caminho)
        return f"![Imagem gerada]({await _link(runtime, caminho)})"

    @tool
    async def gerar_video(prompt: str, runtime: ToolRuntime[Contexto], proporcao: str = "16:9") -> str:
        """Inicia a geração de um vídeo curto a partir de um prompt detalhado em inglês. proporcao: 16:9 ou 9:16. Leva alguns minutos: devolve o ID do vídeo para consultar depois."""
        if motivo := _indisponivel(runtime):
            return motivo
        if proporcao not in ("16:9", "9:16"):
            return "Proporção inválida para vídeo. Use 16:9 ou 9:16."
        try:
            operacao = await gerador.iniciar_video(prompt, proporcao)
        except Exception as e:
            return f"Não foi possível iniciar o vídeo: {e}"
        midia_id = await midias.criar(runtime.context.usuario_id, "video", prompt, "processando", operacao=operacao)
        return f"Vídeo em produção. ID do vídeo: {midia_id}. Leva alguns minutos; consulte com consultar_status_video."

    @tool
    async def consultar_status_video(id_video: str, runtime: ToolRuntime[Contexto]) -> str:
        """Consulta se um vídeo iniciado com gerar_video já ficou pronto. Quando pronto, devolve o link do vídeo."""
        if motivo := _indisponivel(runtime):
            return motivo
        usuario = runtime.context.usuario_id
        midia = await midias.obter(usuario, id_video.strip())
        if not midia or midia["tipo"] != "video":
            return f"Vídeo {id_video} não encontrado."
        if midia["estado"] == "falhou":
            return f"A geração do vídeo falhou: {midia['erro']}"
        if midia["estado"] == "processando":
            try:
                estado = await gerador.estado_video(midia["operacao"])
                if not estado.pronto:
                    return "O vídeo ainda está sendo gerado. Tente de novo em um ou dois minutos."
                if estado.erro:
                    await midias.concluir(usuario, midia["midia_id"], erro=estado.erro)
                    return f"A geração do vídeo falhou: {estado.erro}"
                caminho = _caminho(usuario, "mp4")
                await armazem.enviar(runtime.context.token, caminho, estado.conteudo, "video/mp4")
            except Exception as e:
                return f"Não foi possível consultar o vídeo agora: {e}"
            await midias.concluir(usuario, midia["midia_id"], caminho=caminho)
            midia["caminho"] = caminho
        return f"[Vídeo gerado]({await _link(runtime, midia['caminho'])})"

    return [gerar_imagem, gerar_video, consultar_status_video]
