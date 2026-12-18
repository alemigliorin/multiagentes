"""Planejador de Viagens: analisa uma viagem do portal e devolve propostas estruturadas, que a família aceita ou não."""

import json
from datetime import date
from typing import Literal

from langchain.agents import create_agent
from langchain.agents.middleware import ToolCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from config.settings import settings
from grafo.ferramentas.busca import busca_rapida
from grafo.modelos import obter_modelo
from grafo.prompts import ler_prompt

MAX_BUSCAS = 8
TIPOS = {
    "revisao": "Tarefa: revise a viagem abaixo e aponte buracos, conflitos e pendências.",
    "checklist": "Tarefa: monte o checklist de preparação para a viagem abaixo.",
}
TipoAnalise = Literal["revisao", "checklist"]


class Item(BaseModel):
    titulo: str = Field(description="Ação curta, como uma tarefa (até 80 caracteres)")
    detalhe: str = Field(description="Por que importa, em uma ou duas frases")
    grupo: str = Field(description="Assunto ou categoria do item")
    gravidade: Literal["alta", "media", "baixa"]
    prazo: date | None = Field(default=None, description="Data sugerida para resolver (AAAA-MM-DD)")
    fonte: str | None = Field(default=None, description="Link que sustenta o item")
    confirmado: bool = Field(default=True, description="false quando um requisito oficial não foi confirmado no órgão emissor")


class Analise(BaseModel):
    resumo: str
    itens: list[Item]


def criar_planejador(modelo: BaseChatModel | None = None, ferramentas: list | None = None):
    return create_agent(
        modelo or obter_modelo(settings.VIAGENS_MODEL_ID),
        tools=ferramentas if ferramentas is not None else [busca_rapida],
        system_prompt=ler_prompt("planejador_viagens"),
        response_format=ToolStrategy(Analise),
        middleware=[ToolCallLimitMiddleware(tool_name="busca_rapida", run_limit=MAX_BUSCAS)],
        name="planejador_viagens",
    )


def _ja_na_viagem(viagem: dict) -> str:
    """Tarefas e reservas em lista curta: o modelo compara melhor com ela do que com o JSON inteiro."""
    linhas = [f"- tarefa{' (feita)' if t.get('feito') else ''}: {t['titulo']}" for t in viagem.get("tarefas") or []]
    linhas += [f"- reserva ({r.get('situacao')}): {r['titulo']}" for r in viagem.get("reservas") or []]
    situacoes = {"pendente": "proposta ainda pendente", "descartada": "proposta descartada pela família", "aceita": "proposta já aceita"}
    linhas += [f"- {situacoes.get(p.get('situacao'), 'proposta')}: {p['titulo']}" for p in viagem.get("propostas") or []]
    return "\n".join(linhas) or "- (nada ainda)"


def pedido_de_analise(tipo: TipoAnalise, viagem: dict, hoje: date) -> str:
    dados = json.dumps(viagem, ensure_ascii=False, default=str)
    return f"{TIPOS[tipo]}\n\nHoje é {hoje.isoformat()}.\n\nJá está na viagem (não repita nada disto, nem com outras palavras):\n{_ja_na_viagem(viagem)}\n\nDados da viagem (JSON):\n{dados}"
