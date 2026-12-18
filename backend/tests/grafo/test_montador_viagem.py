"""Entrega 3 da 3c: conferência do plano (dias, fontes, prazos, documentos primeiro) e a rota do plano (modelo simulado)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from api_v2.conversas import ConversasEmMemoria
from dados.viagens import ViagensEmMemoria
from grafo.especialistas.montador_viagem import PlanoViagem, criar_montador, finalizar_plano, pedido_de_plano
from main import criar_app
from tests.api_v2.tokens import ChaveTeste, verificador_de_teste
from tests.grafo.conftest import ModeloFalso
from tests.grafo.test_planejador_viagens import busca_rapida
from tests.grafo.test_servidor import ler_eventos

INICIO, FIM, HOJE = date(2027, 7, 10), date(2027, 7, 12), date(2026, 12, 18)
PLANO = {
    "resumo": "Cinco pessoas, base em Gramado.",
    "dias": [
        {"data": "2027-07-11", "titulo": "Lago Negro", "atividades": [{"hora": "10:00", "texto": "Lago Negro", "destaque": True}]},
        {"data": "2027-07-10", "titulo": "Chegada"},
        {"data": "2027-07-11", "titulo": "Repetido"},
        {"data": "2027-07-20", "titulo": "Fora da viagem"},
    ],
    "tarefas": [
        {"grupo": "Reservas", "titulo": "Reservar carro", "prazo": "2027-03-01", "nota": "Comparar 3 cotações."},
        {"grupo": "documentos", "titulo": "RG da bebê", "prazo": "2027-08-01", "fonte": "https://inventado.example/rg", "confirmado": True},
        {"grupo": "Documentos", "titulo": "Certidão no voo", "prazo": "2026-01-01", "fonte": "https://www.gov.br/anac/x", "confirmado": True},
    ],
    "reservas": [{"tipo": "Hospedagem", "titulo": "Hotel em Gramado", "data": "2027-07-10", "fonte": "https://inventado.example/hotel"}],
    "custos": [{"item": "Hospedagem", "minimo": 9000, "maximo": 18000}],
}


def test_finalizar_plano_confere_tudo():
    pronto = finalizar_plano(PlanoViagem.model_validate(PLANO), INICIO, FIM, ["... https://www.gov.br/anac/x ..."], HOJE)
    assert [(d["data"], d["titulo"]) for d in pronto["dias"]] == [("2027-07-10", "Chegada"), ("2027-07-11", "Lago Negro")]
    assert [t["titulo"] for t in pronto["tarefas"]] == ["RG da bebê", "Certidão no voo", "Reservar carro"]  # documentos primeiro
    rg, certidao, carro = pronto["tarefas"]
    assert rg["grupo"] == "Documentos" and rg["prazo"] == "2027-07-09" and "inventado" not in rg["nota"] and "A confirmar no órgão emissor." in rg["nota"]
    assert certidao["prazo"] == "2026-12-18" and certidao["nota"] == "Fonte: https://www.gov.br/anac/x"
    assert carro["nota"] == "Comparar 3 cotações."
    assert pronto["reservas"] == [{"tipo": "Hospedagem", "titulo": "Hotel em Gramado", "situacao": "a reservar", "data": "2027-07-10", "nota": None, "link": None}]
    assert pronto["custos"] == [{"item": "Hospedagem", "minimo": 9000.0, "maximo": 18000.0, "estimado": True}]


def test_pedido_lista_as_datas_e_esconde_plano_antigo():
    pedido = pedido_de_plano({"destino": "Gramado", "plano": {"velho": 1}}, INICIO, FIM, [], [], HOJE)
    assert "2027-07-10, 2027-07-11, 2027-07-12" in pedido and "velho" not in pedido and '"destino": "Gramado"' in pedido


@pytest.fixture
def chave():
    return ChaveTeste()


def preparar(chave, esboco):
    viagens = ViagensEmMemoria()
    montador = criar_montador(modelo=ModeloFalso(responses=[AIMessage("", tool_calls=[{"name": "PlanoViagem", "args": PLANO, "id": "p1"}])]), ferramentas=[busca_rapida])
    app = criar_app(grafo=object(), conversas=ConversasEmMemoria(), verificador=verificador_de_teste(chave), viagens=viagens, planejador=object(), montador=montador)
    cab = {"Authorization": f"Bearer {chave.token(app_metadata={'apps': ['viagens']})}"}
    return app, viagens, cab, esboco


def test_rota_grava_o_plano_no_rascunho(chave):
    app, viagens, cab, _ = preparar(chave, None)
    with TestClient(app) as c:
        rid = c.post("/v2/viagens/rascunhos", headers=cab).json()["id"]
        viagens.rascunhos[rid]["esboco"] = {"destino": "Gramado"}
        eventos = ler_eventos(c.post(f"/v2/viagens/rascunhos/{rid}/plano", json={"inicio": "2027-07-10", "fim": "2027-07-12"}, headers=cab).text)
    assert [nome for nome, _ in eventos] == ["inicio", "resultado", "fim"]
    salvo = viagens.rascunhos[rid]["esboco"]
    assert salvo["destino"] == "Gramado" and salvo["inicio"] == "2027-07-10" and len(salvo["plano"]["dias"]) == 2


def test_rota_exige_destino_e_datas_validas(chave):
    app, viagens, cab, _ = preparar(chave, None)
    with TestClient(app) as c:
        rid = c.post("/v2/viagens/rascunhos", headers=cab).json()["id"]
        assert c.post(f"/v2/viagens/rascunhos/{rid}/plano", json={"inicio": "2027-07-10", "fim": "2027-07-12"}, headers=cab).status_code == 409
        viagens.rascunhos[rid]["esboco"] = {"destino": "Gramado"}
        assert c.post(f"/v2/viagens/rascunhos/{rid}/plano", json={"inicio": "2027-07-12", "fim": "2027-07-10"}, headers=cab).status_code == 422
        assert c.post(f"/v2/viagens/rascunhos/{rid}/plano", json={"inicio": "2027-07-01", "fim": "2027-08-15"}, headers=cab).status_code == 422
