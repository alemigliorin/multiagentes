"""Sugerir roteiro: dias a sugerir, conversão em propostas por dia e a rota de análise com tipo roteiro (modelo simulado)."""

import copy
from datetime import date

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from api_v2.conversas import ConversasEmMemoria
from dados.viagens import ViagensEmMemoria
from grafo.especialistas.sugestor_roteiro import SugestaoRoteiro, criar_sugestor_roteiro, dias_a_sugerir, pedido_de_roteiro, propostas_de_roteiro
from main import criar_app
from tests.api_v2.tokens import ChaveTeste, verificador_de_teste
from tests.grafo.conftest import ModeloFalso
from tests.grafo.test_planejador_viagens import busca_rapida, buscas
from tests.grafo.test_servidor import ler_eventos

VIAGEM_ID = "5f0c2a1e-1111-4222-8333-444455556666"
CHEIO = [{"hora": "09:00", "texto": "a"}, {"hora": "12:00", "texto": "b"}, {"hora": "15:00", "texto": "c"}]
VIAGEM = {
    "nome": "Uruguai",
    "destino": "Punta del Este",
    "inicio": date(2027, 2, 5),
    "fim": date(2027, 2, 8),
    "resumo": "Cinco pessoas.",
    "dias": [
        {"data": date(2027, 2, 5), "titulo": "Chegada", "local": "Punta", "dica": None, "atividades": CHEIO},
        {"data": date(2027, 2, 6), "titulo": "Praia", "local": "Punta", "dica": None, "atividades": [{"hora": None, "texto": "Praia Brava"}]},
    ],
    "reservas": [],
    "tarefas": [],
    "custos": [],
}


def dia(data: str, titulo: str = "Casapueblo e pôr do sol") -> dict:
    return {
        "data": data,
        "titulo": titulo,
        "local": "Punta Ballena",
        "dica": "Sair às 16h.",
        "atividades": [{"hora": "16:00", "texto": "Casapueblo", "destaque": True}, {"hora": "19:30", "texto": "Pôr do sol"}],
        "porque": "Dia leve depois da praia.",
        "fonte": "https://example.org/casapueblo",
    }


SUGESTAO = {"resumo": "Dias leves.", "dias": [dia("2027-02-07"), dia("2027-02-06", "Praia e La Barra"), dia("2027-02-05"), dia("2027-02-07", "Repetido")]}


def test_dias_a_sugerir_pula_dias_cheios():
    assert dias_a_sugerir(VIAGEM) == [date(2027, 2, 6), date(2027, 2, 7), date(2027, 2, 8)]


def test_pedido_lista_datas_com_dia_da_semana():
    pedido = pedido_de_roteiro(VIAGEM, date(2026, 12, 18))
    assert "Dias a sugerir: 2027-02-06 sáb, 2027-02-07 dom, 2027-02-08 seg" in pedido


def test_propostas_um_dia_por_data_e_so_datas_pedidas():
    itens = propostas_de_roteiro(SugestaoRoteiro.model_validate(SUGESTAO), VIAGEM)
    assert [i["dados"]["data"] for i in itens] == ["2027-02-06", "2027-02-07"]  # 05/02 está cheio; o 07 repetido sai
    primeiro = itens[0]
    assert primeiro["tipo"] == "dia" and primeiro["titulo"] == "Roteiro de 06/02 (sáb): Praia e La Barra"
    assert primeiro["detalhe"] == "Dia leve depois da praia." and primeiro["fonte"] == "https://example.org/casapueblo"
    assert set(primeiro["dados"]) == {"data", "titulo", "local", "dica", "atividades"}
    assert primeiro["dados"]["atividades"][0] == {"hora": "16:00", "texto": "Casapueblo", "destaque": True}


@pytest.fixture
def chave():
    return ChaveTeste()


def sugestor_falso(com_busca=True):
    passos = [AIMessage("", tool_calls=[{"name": "busca_rapida", "args": {"consulta": "casapueblo horário"}, "id": "b1"}])] if com_busca else []
    return criar_sugestor_roteiro(modelo=ModeloFalso(responses=[*passos, AIMessage("", tool_calls=[{"name": "SugestaoRoteiro", "args": SUGESTAO, "id": "r1"}])]), ferramentas=[busca_rapida])


@pytest.fixture
def cliente(chave):
    app = criar_app(
        grafo=object(),
        conversas=ConversasEmMemoria(),
        verificador=verificador_de_teste(chave),
        viagens=ViagensEmMemoria({VIAGEM_ID: copy.deepcopy(VIAGEM)}),
        planejador=object(),
        sugestor_roteiro=sugestor_falso(),
    )
    with TestClient(app) as c:
        yield c


def test_roteiro_pela_rota_de_analise_grava_propostas_de_dia(cliente, chave):
    buscas.clear()
    cabecalho = {"Authorization": f"Bearer {chave.token(app_metadata={'apps': ['viagens']})}"}
    resposta = cliente.post(f"/v2/viagens/{VIAGEM_ID}/analise", json={"tipo": "roteiro"}, headers=cabecalho)
    eventos = ler_eventos(resposta.text)
    assert [nome for nome, _ in eventos] == ["inicio", "busca", "resultado", "fim"]
    resultado = eventos[2][1]
    assert [i["tipo"] for i in resultado["itens"]] == ["dia", "dia"] and all(i["situacao"] == "pendente" and i["origem"] == "roteiro" for i in resultado["itens"])
    assert buscas == ["casapueblo horário"]


def test_sem_dia_a_sugerir_nao_chama_o_modelo_nem_conta_limite(chave):
    from api_v2.limites import LimitadorDiario

    cheia = {**copy.deepcopy(VIAGEM), "dias": [{"data": date(2027, 2, d), "titulo": "x", "local": None, "dica": None, "atividades": CHEIO} for d in range(5, 9)]}
    app = criar_app(
        grafo=object(),
        conversas=ConversasEmMemoria(),
        verificador=verificador_de_teste(chave),
        viagens=ViagensEmMemoria({VIAGEM_ID: cheia}),
        planejador=object(),
        sugestor_roteiro=object(),  # chamar o modelo quebraria
        limitador_viagens=LimitadorDiario(por_dia=1),
    )
    cabecalho = {"Authorization": f"Bearer {chave.token(app_metadata={'apps': ['viagens']})}"}
    with TestClient(app) as c:
        for _ in range(2):
            eventos = ler_eventos(c.post(f"/v2/viagens/{VIAGEM_ID}/analise", json={"tipo": "roteiro"}, headers=cabecalho).text)
            assert [nome for nome, _ in eventos] == ["inicio", "resultado", "fim"] and eventos[1][1]["itens"] == []
