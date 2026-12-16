from langchain.tools import ToolRuntime, tool

from grafo.contexto import Contexto


def ferramentas_transcricoes(transcricoes) -> list:
    @tool
    async def listar_criadores(runtime: ToolRuntime[Contexto]) -> str:
        """Lista os criadores de conteúdo que têm roteiros de Reels (transcrições) na base, com a quantidade de cada um."""
        criadores = await transcricoes.criadores(runtime.context.usuario_id)
        if not criadores:
            return "Nenhum criador cadastrado na base."
        return "\n".join(f"- {nome} ({total} roteiros)" for nome, total in criadores.items())

    @tool
    async def roteiros_do_criador(criador: str, runtime: ToolRuntime[Contexto]) -> str:
        """Devolve as transcrições dos Reels de um criador da base, para modelar o estilo dele. Use o nome exatamente como aparece em listar_criadores."""
        textos = await transcricoes.do_criador(runtime.context.usuario_id, criador)
        if not textos:
            disponiveis = ", ".join(await transcricoes.criadores(runtime.context.usuario_id)) or "nenhum"
            return f"Criador '{criador}' não encontrado. Disponíveis: {disponiveis}."
        return "\n\n".join(f"Roteiro {i}\n{texto.strip()}\n###" for i, texto in enumerate(textos, 1))

    return [listar_criadores, roteiros_do_criador]
