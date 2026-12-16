"""Peças comuns aos especialistas: criação do agente e da ferramenta de delegação usada pelo orquestrador."""

import logging

from langchain.agents import create_agent
from langchain.tools import ToolRuntime, tool
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage

from config.settings import settings
from grafo.contexto import Contexto
from grafo.modelos import obter_modelo
from grafo.prompts import ler_prompt

log = logging.getLogger(__name__)


def criar_especialista(nome: str, ferramentas: list, modelo: BaseChatModel | None = None, prompt: str | None = None):
    return create_agent(
        modelo or obter_modelo(settings.DEFAULT_MODEL_ID),
        tools=ferramentas,
        system_prompt=ler_prompt(prompt or nome),
        context_schema=Contexto,
        name=nome,
    )


def ferramenta_de_delegacao(nome: str, rotulo: str, descricao: str, especialista):
    """Expõe um especialista ao orquestrador como ferramenta `acionar_<nome>`, emitindo eventos de início e fim."""

    async def acionar(tarefa: str, runtime: ToolRuntime[Contexto]) -> str:
        runtime.stream_writer({"tipo": "delegacao_inicio", "agente": nome, "tarefa": tarefa})
        try:
            resultado = await especialista.ainvoke({"messages": [HumanMessage(tarefa)]}, context=runtime.context)
            resposta = resultado["messages"][-1].text
        except Exception:
            log.exception("Falha no especialista %s", nome)
            resposta = f"O {rotulo} falhou ao executar a tarefa."
        runtime.stream_writer({"tipo": "delegacao_fim", "agente": nome})
        return resposta

    acionar.__name__ = f"acionar_{nome}"
    return tool(f"acionar_{nome}", description=descricao)(acionar)
