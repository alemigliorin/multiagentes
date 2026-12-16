"""Orquestrador: recebe a mensagem, delega aos especialistas (ferramentas) e consolida a resposta."""

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, wrap_model_call
from langchain_core.language_models import BaseChatModel
from langgraph.types import Checkpointer

from config.settings import settings
from grafo.contexto import Contexto
from grafo.equipe import EQUIPE, Servicos, criar_equipe
from grafo.especialistas.base import ferramenta_de_delegacao
from grafo.modelos import obter_modelo
from grafo.prompts import ler_prompt

__all__ = ["Contexto", "criar_orquestrador"]


def _aviso_equipe() -> str:
    nomes = ", ".join(f"**{e.rotulo}** (`acionar_{e.nome}`)" for e in EQUIPE)
    return f"""

## Equipe disponível nesta versão
Ferramentas de delegação disponíveis: {nomes}. Se um pedido exigir um especialista que não está nesta lista, responda você mesmo da melhor forma e avise que ele ainda não está disponível.
Os especialistas não guardam memória entre chamadas: inclua na tarefa todo o contexto da conversa de que eles precisam.
Nunca invente dados que só os especialistas têm (base de roteiros, documentos internos, mídias): acione o especialista responsável.
"""


@wrap_model_call
async def escolher_modelo(request: ModelRequest, handler):
    contexto = request.runtime.context
    if contexto and contexto.modelo:
        request = request.override(model=obter_modelo(contexto.modelo))
    return await handler(request)


def criar_orquestrador(
    checkpointer: Checkpointer = None,
    modelo: BaseChatModel | None = None,
    servicos: Servicos | None = None,
    especialistas: dict | None = None,
    pesquisador=None,
):
    prontos = dict(especialistas or {})
    if pesquisador is not None:
        prontos["pesquisador"] = pesquisador
    equipe = criar_equipe(servicos or Servicos(), prontos=prontos)
    ferramentas = [ferramenta_de_delegacao(e.nome, e.rotulo, e.descricao, equipe[e.nome]) for e in EQUIPE]

    return create_agent(
        modelo or obter_modelo(settings.ORCHESTRATOR_MODEL_ID),
        tools=ferramentas,
        system_prompt=ler_prompt("orquestrador") + _aviso_equipe(),
        middleware=[escolher_modelo],
        context_schema=Contexto,
        checkpointer=checkpointer,
        name="orquestrador",
    )
