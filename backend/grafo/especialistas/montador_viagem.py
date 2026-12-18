"""Montador de Viagens (3c, entrega 3): transforma o esboço da conversa num plano completo, que o portal mostra
para a família revisar e, com "Criar viagem", grava como uma viagem nova (dias, atividades, tarefas, reservas, custos).
"""

import json
from datetime import date, timedelta
from typing import Literal

from langchain.agents import create_agent
from langchain.agents.middleware import ToolCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from config.settings import settings
from grafo.especialistas.condutor_viagem import perfil_da_familia, viagens_passadas
from grafo.ferramentas.busca import busca_rapida
from grafo.modelos import obter_modelo
from grafo.prompts import ler_prompt

MAX_BUSCAS = 6
MAX_DIAS = 31
GRUPO_DOCUMENTOS = "Documentos"


class AtividadePlano(BaseModel):
    hora: str | None = None
    texto: str
    destaque: bool = False


class DiaPlano(BaseModel):
    data: date
    titulo: str
    local: str | None = None
    dica: str | None = None
    atividades: list[AtividadePlano] = Field(default_factory=list)


class TarefaPlano(BaseModel):
    grupo: str
    titulo: str
    prazo: date | None = None
    nota: str | None = None
    fonte: str | None = None
    confirmado: bool = False


class ReservaPlano(BaseModel):
    tipo: Literal["Voo", "Hospedagem", "Transporte", "Passeio", "Seguro", "Outro"] = "Outro"
    titulo: str
    data: date | None = None
    nota: str | None = None
    fonte: str | None = None


class CustoPlano(BaseModel):
    item: str
    minimo: float | None = None
    maximo: float | None = None


class PlanoViagem(BaseModel):
    resumo: str
    dias: list[DiaPlano]
    tarefas: list[TarefaPlano]
    reservas: list[ReservaPlano] = Field(default_factory=list)
    custos: list[CustoPlano] = Field(default_factory=list)


def criar_montador(modelo: BaseChatModel | None = None, ferramentas: list | None = None):
    return create_agent(
        modelo or obter_modelo(settings.VIAGENS_MODEL_ID),
        tools=ferramentas if ferramentas is not None else [busca_rapida],
        system_prompt=ler_prompt("montador_viagem"),
        response_format=ToolStrategy(PlanoViagem),
        middleware=[ToolCallLimitMiddleware(tool_name="busca_rapida", run_limit=MAX_BUSCAS)],
        name="montador_viagem",
    )


def pedido_de_plano(esboco: dict, inicio: date, fim: date, viajantes: list[dict], passadas: list[dict], hoje: date) -> str:
    sem_plano = {k: v for k, v in esboco.items() if k != "plano"}
    datas = ", ".join((inicio + timedelta(days=i)).isoformat() for i in range((fim - inicio).days + 1))
    return (
        f"Hoje é {hoje.isoformat()}. A viagem vai de {inicio.isoformat()} a {fim.isoformat()}.\n"
        f"Datas do roteiro (um dia para cada): {datas}\n\n"
        f"{perfil_da_familia(viajantes, {'inicio': inicio}, hoje)}\n\n"
        f"<viagens_passadas>\n{viagens_passadas(passadas)}\n</viagens_passadas>\n\n"
        f"<esboco>\n{json.dumps(sem_plano, ensure_ascii=False, default=str)}\n</esboco>"
    )


def _nota_com_fonte(nota: str | None, fonte: str | None, documento: bool, confirmado: bool) -> str | None:
    partes = [nota] if nota else []
    if fonte:
        partes.append(f"Fonte: {fonte}")
    if documento and not confirmado:
        partes.append("A confirmar no órgão emissor.")
    return "\n".join(partes) or None


def finalizar_plano(plano: PlanoViagem, inicio: date, fim: date, resultados_de_busca: list[str], hoje: date) -> dict:
    """Confere o que o modelo devolveu e entrega o plano no formato das tabelas do portal.

    - um dia por data, só dentro da viagem;
    - link só se veio de uma busca; documento sem fonte conferida nunca fica confirmado;
    - prazo depois do embarque vira a véspera, e prazo já vencido vira hoje;
    - tarefas de documento primeiro.
    """
    textos = "\n".join(resultados_de_busca)

    def conferida(url: str | None) -> str | None:
        return url if url and url in textos else None

    dias, vistas = [], set()
    for d in sorted(plano.dias, key=lambda d: d.data):
        if inicio <= d.data <= fim and d.data not in vistas:
            vistas.add(d.data)
            dias.append(d.model_dump(mode="json"))

    tarefas = []
    for t in plano.tarefas:
        fonte = conferida(t.fonte)
        documento = t.grupo.strip().lower() == GRUPO_DOCUMENTOS.lower()
        prazo = t.prazo
        if prazo is not None:
            prazo = max(min(prazo, inicio - timedelta(days=1)), hoje)
        tarefas.append(
            {
                "grupo": GRUPO_DOCUMENTOS if documento else t.grupo,
                "titulo": t.titulo,
                "prazo": prazo.isoformat() if prazo else None,
                "nota": _nota_com_fonte(t.nota, fonte, documento, t.confirmado and fonte is not None),
            }
        )
    tarefas.sort(key=lambda t: t["grupo"] != GRUPO_DOCUMENTOS)

    reservas = [{"tipo": r.tipo, "titulo": r.titulo, "situacao": "a reservar", "data": r.data.isoformat() if r.data else None, "nota": r.nota, "link": conferida(r.fonte)} for r in plano.reservas]
    custos = [{"item": c.item, "minimo": c.minimo, "maximo": c.maximo, "estimado": True} for c in plano.custos]
    return {"resumo": plano.resumo, "inicio": inicio.isoformat(), "fim": fim.isoformat(), "dias": dias, "tarefas": tarefas, "reservas": reservas, "custos": custos}
