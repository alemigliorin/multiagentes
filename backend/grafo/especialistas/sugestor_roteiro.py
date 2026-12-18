"""Sugestor de roteiro: propõe o roteiro dos dias vazios ou com pouca coisa, um dia por proposta.

Usa o mesmo modelo e a mesma busca do Planejador. Só propõe: cada dia vira proposta pendente
(`tipo = "dia"`) e o portal grava dia e atividades se a família aceitar.
"""

import json
from datetime import date, timedelta

from langchain.agents import create_agent
from langchain.agents.middleware import ToolCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from config.settings import settings
from grafo.especialistas.planejador_viagens import MAX_BUSCAS, _ja_na_viagem
from grafo.ferramentas.busca import busca_rapida
from grafo.modelos import obter_modelo
from grafo.prompts import ler_prompt

POUCAS_ATIVIDADES = 2  # dia com até 2 atividades ainda recebe sugestão
SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


class Atividade(BaseModel):
    hora: str | None = Field(default=None, description="HH:MM ou vazio")
    texto: str
    destaque: bool = False


class DiaSugerido(BaseModel):
    data: date
    titulo: str = Field(description="Tema do dia, até 60 caracteres")
    local: str | None = None
    dica: str | None = None
    atividades: list[Atividade]
    porque: str = Field(description="Por que esse dia faz sentido, em uma ou duas frases")
    fonte: str | None = None


class SugestaoRoteiro(BaseModel):
    resumo: str
    dias: list[DiaSugerido]


def criar_sugestor_roteiro(modelo: BaseChatModel | None = None, ferramentas: list | None = None):
    return create_agent(
        modelo or obter_modelo(settings.VIAGENS_MODEL_ID),
        tools=ferramentas if ferramentas is not None else [busca_rapida],
        system_prompt=ler_prompt("sugestor_roteiro"),
        response_format=ToolStrategy(SugestaoRoteiro),
        middleware=[ToolCallLimitMiddleware(tool_name="busca_rapida", run_limit=MAX_BUSCAS)],
        name="sugestor_roteiro",
    )


def _data(valor) -> date | None:
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def dias_a_sugerir(viagem: dict) -> list[date]:
    """Datas da viagem sem dia montado ou com poucas atividades."""
    inicio, fim = _data(viagem.get("inicio")), _data(viagem.get("fim"))
    if not inicio or not fim or fim < inicio:
        return []
    cheios = {_data(d.get("data")) for d in viagem.get("dias") or [] if len(d.get("atividades") or []) > POUCAS_ATIVIDADES}
    return [d for d in (inicio + timedelta(n) for n in range((fim - inicio).days + 1)) if d not in cheios]


def ddmm(d: date) -> str:
    return f"{d:%d/%m} ({SEMANA[d.weekday()]})"


def pedido_de_roteiro(viagem: dict, hoje: date) -> str:
    datas = dias_a_sugerir(viagem)
    lista = ", ".join(f"{d.isoformat()} {SEMANA[d.weekday()]}" for d in datas) or "(nenhum: devolva a lista vazia)"
    dados = json.dumps(viagem, ensure_ascii=False, default=str)
    return f"Tarefa: sugira o roteiro dos dias abaixo.\n\nHoje é {hoje.isoformat()}.\n\nDias a sugerir: {lista}\n\nJá está na viagem (não repita nada disto):\n{_ja_na_viagem(viagem)}\n\nDados da viagem (JSON):\n{dados}"


def propostas_de_roteiro(sugestao: SugestaoRoteiro, viagem: dict) -> list[dict]:
    """Um item por dia pedido (descarta datas fora da lista e repetidas), no formato das propostas."""
    permitidas, vistas, itens = set(dias_a_sugerir(viagem)), set(), []
    for dia in sugestao.dias:
        if dia.data not in permitidas or dia.data in vistas or not dia.atividades:
            continue
        vistas.add(dia.data)
        itens.append(
            {
                "tipo": "dia",
                "titulo": f"Roteiro de {ddmm(dia.data)}: {dia.titulo}"[:200],
                "detalhe": dia.porque,
                "grupo": dia.local,
                "gravidade": "baixa",
                "prazo": None,
                "fonte": dia.fonte,
                "confirmado": True,
                "dados": dia.model_dump(mode="json", exclude={"porque", "fonte"}),
            }
        )
    return sorted(itens, key=lambda i: i["dados"]["data"])
