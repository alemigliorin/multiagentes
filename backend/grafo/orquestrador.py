"""Orquestrador: recebe a mensagem, delega aos especialistas (ferramentas) e consolida a resposta."""

import logging
from dataclasses import dataclass

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, wrap_model_call
from langchain.tools import ToolRuntime, tool
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langgraph.types import Checkpointer

from config.settings import settings
from grafo.especialistas.pesquisador import criar_pesquisador
from grafo.modelos import obter_modelo
from grafo.prompts import ler_prompt

log = logging.getLogger(__name__)

AVISO_PROTOTIPO = """

## Equipe disponível nesta versão
Por enquanto só o **Pesquisador** está disponível (ferramenta `acionar_pesquisador`). Para pedidos que exigiriam outro especialista, responda você mesmo da melhor forma e avise que o especialista ainda não está disponível.
"""


@dataclass
class Contexto:
    """Dados de cada execução: quem pediu e qual modelo o orquestrador deve usar."""

    usuario_id: str = "dev"
    modelo: str | None = None


@wrap_model_call
async def escolher_modelo(request: ModelRequest, handler):
    contexto = request.runtime.context
    if contexto and contexto.modelo:
        request = request.override(model=obter_modelo(contexto.modelo))
    return await handler(request)


def criar_orquestrador(checkpointer: Checkpointer = None, modelo: BaseChatModel | None = None, pesquisador=None):
    pesquisador = pesquisador or criar_pesquisador()

    @tool
    async def acionar_pesquisador(tarefa: str, runtime: ToolRuntime[Contexto]) -> str:
        """Delega ao Pesquisador uma busca de dados reais e atualizados na internet. Descreva na tarefa exatamente o que precisa ser pesquisado."""
        runtime.stream_writer({"tipo": "delegacao_inicio", "agente": "pesquisador", "tarefa": tarefa})
        try:
            resultado = await pesquisador.ainvoke({"messages": [HumanMessage(tarefa)]})
            resposta = resultado["messages"][-1].text
        except Exception:
            log.exception("Falha no pesquisador")
            resposta = "O Pesquisador falhou ao executar a tarefa."
        runtime.stream_writer({"tipo": "delegacao_fim", "agente": "pesquisador"})
        return resposta

    return create_agent(
        modelo or obter_modelo(settings.ORCHESTRATOR_MODEL_ID),
        tools=[acionar_pesquisador],
        system_prompt=ler_prompt("orquestrador") + AVISO_PROTOTIPO,
        middleware=[escolher_modelo],
        context_schema=Contexto,
        checkpointer=checkpointer,
        name="orquestrador",
    )
