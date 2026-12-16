from langchain.tools import ToolRuntime, tool

from grafo.contexto import Contexto


def ferramentas_documentos(documentos, embeddings) -> list:
    @tool
    async def listar_documentos(runtime: ToolRuntime[Contexto]) -> str:
        """Lista os documentos (PDFs) indexados na base do usuário."""
        lista = await documentos.listar(runtime.context.usuario_id)
        if not lista:
            return "Nenhum documento indexado."
        return "\n".join(f"- {d['nome']} ({d['paginas']} páginas)" for d in lista)

    @tool
    async def buscar_nos_documentos(consulta: str, runtime: ToolRuntime[Contexto]) -> str:
        """Busca nos documentos (PDFs) indexados os trechos mais relacionados à consulta. Use termos específicos (empresa, período, indicador)."""
        vetor = await embeddings.aembed_query(consulta)
        trechos = await documentos.buscar(runtime.context.usuario_id, vetor)
        if not trechos:
            return "Nenhum documento indexado."
        return "\n\n".join(f"[{t['nome']}, página {t['pagina']}]\n{t['conteudo']}" for t in trechos)

    return [listar_documentos, buscar_nos_documentos]
