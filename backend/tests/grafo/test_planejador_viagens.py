"""Planejador de Viagens e a rota /v2/viagens/{id}/analise, com modelo e busca simulados (sem APIs reais)."""

import copy
from datetime import date

import pytest
from fastapi.testclient import TestClient
from langchain.tools import tool
from langchain_core.messages import AIMessage

from api_v2.conversas import ConversasEmMemoria
from api_v2.limites import LimitadorDiario
from dados.viagens import ViagensEmMemoria, chave_titulo, novas_propostas
from grafo.especialistas.planejador_viagens import criar_planejador, pedido_de_analise
from main import criar_app
from tests.api_v2.tokens import ChaveTeste, verificador_de_teste
from tests.grafo.conftest import ModeloFalso
from tests.grafo.test_servidor import ler_eventos

VIAGEM_ID = "5f0c2a1e-1111-4222-8333-444455556666"
VIAGEM = {
    "nome": "Uruguai",
    "destino": "Montevidéu",
    "inicio": date(2027, 3, 10),
    "fim": date(2027, 3, 15),
    "dias": [{"data": date(2027, 3, 10), "titulo": "Chegada", "local": "Montevidéu", "dica": None, "atividades": []}],
    "reservas": [],
    "tarefas": [{"grupo": "Documentos", "titulo": "Conferir RG", "prazo": None, "nota": None, "feito": False}],
    "custos": [],
}
ANALISE = {
    "resumo": "Falta hospedagem em uma noite.",
    "itens": [
        {"titulo": "Reservar hotel para 12/03", "detalhe": "Noite sem hospedagem.", "grupo": "Hospedagem", "gravidade": "alta", "prazo": "2027-02-01"},
        {"titulo": "Conferir documento de entrada", "detalhe": "Não confirmado no órgão oficial.", "grupo": "Documentos", "gravidade": "media", "confirmado": False},
    ],
}
buscas: list[str] = []


@tool
async def busca_rapida(consulta: str) -> str:
    """Busca simulada."""
    buscas.append(consulta)
    return "Museu fechado às segundas (fonte: site oficial)."


def respostas_do_modelo(com_busca: bool = True) -> list[AIMessage]:
    passos = [AIMessage("", tool_calls=[{"name": "busca_rapida", "args": {"consulta": "museu montevidéu horário"}, "id": "b1"}])] if com_busca else []
    return [*passos, AIMessage("", tool_calls=[{"name": "Analise", "args": ANALISE, "id": "r1"}])]


def planejador_falso(respostas: list[AIMessage]):
    return criar_planejador(modelo=ModeloFalso(responses=respostas), ferramentas=[busca_rapida])


@pytest.fixture
def chave():
    return ChaveTeste()


@pytest.fixture
def montar(chave):
    clientes = []

    def _montar(planejador=None, limitador=None, viagens=None):
        app = criar_app(
            grafo=object(),
            conversas=ConversasEmMemoria(),
            verificador=verificador_de_teste(chave),
            viagens=viagens or ViagensEmMemoria({VIAGEM_ID: copy.deepcopy(VIAGEM)}),
            planejador=planejador or planejador_falso(respostas_do_modelo()),
            limitador_viagens=limitador,
        )
        cliente = TestClient(app)
        cliente.__enter__()
        clientes.append(cliente)
        return cliente

    yield _montar
    for cliente in clientes:
        cliente.__exit__(None, None, None)


def cabecalho(chave, apps=("viagens",)):
    return {"Authorization": f"Bearer {chave.token(app_metadata={'apps': list(apps)})}"}


def analisar(cliente, cabecalhos, tipo="revisao", viagem_id=VIAGEM_ID):
    return cliente.post(f"/v2/viagens/{viagem_id}/analise", json={"tipo": tipo}, headers=cabecalhos)


def test_pedido_leva_tarefa_data_de_hoje_e_viagem():
    texto = pedido_de_analise("checklist", VIAGEM, date(2026, 12, 17))
    assert "checklist de preparação" in texto
    assert "Hoje é 2026-12-17" in texto
    assert '"destino": "Montevidéu"' in texto and "2027-03-10" in texto
    assert "não repita" in texto and "- tarefa: Conferir RG" in texto


async def test_planejador_busca_e_devolve_analise_estruturada():
    buscas.clear()
    resultado = await planejador_falso(respostas_do_modelo()).ainvoke({"messages": [("user", "revise")]})
    assert buscas == ["museu montevidéu horário"]
    analise = resultado["structured_response"]
    assert analise.itens[0].prazo == date(2027, 2, 1)
    assert analise.itens[1].confirmado is False


def test_analise_transmite_buscas_e_resultado(montar, chave):
    resposta = analisar(montar(), cabecalho(chave))
    assert resposta.status_code == 200
    eventos = ler_eventos(resposta.text)
    assert [nome for nome, _ in eventos] == ["inicio", "busca", "resultado", "fim"]
    assert eventos[1][1] == {"consulta": "museu montevidéu horário"}
    resultado = eventos[2][1]
    assert resultado["resumo"] == ANALISE["resumo"]
    assert resultado["itens"][0]["prazo"] == "2027-02-01"
    assert resultado["itens"][1]["confirmado"] is False


def test_conta_so_do_portal_usa_a_analise_mas_nao_o_chat(montar, chave):
    cliente = montar()
    assert analisar(cliente, cabecalho(chave)).status_code == 200
    assert cliente.get("/v2/modelos", headers=cabecalho(chave)).status_code == 403


def test_conta_so_do_multiagentes_nao_usa_a_analise(montar, chave):
    resposta = analisar(montar(), cabecalho(chave, apps=("multiagentes",)))
    assert resposta.status_code == 403
    assert resposta.json()["detail"] == "Sua conta não tem acesso ao portal de viagens."


def test_analise_exige_token(montar):
    assert montar().post(f"/v2/viagens/{VIAGEM_ID}/analise", json={"tipo": "revisao"}).status_code == 401


def test_viagem_inexistente_da_404(montar, chave):
    assert analisar(montar(), cabecalho(chave), viagem_id="00000000-0000-4000-8000-000000000000").status_code == 404


@pytest.mark.parametrize(("tipo", "viagem_id"), [("outro", VIAGEM_ID), ("revisao", "nao-e-uuid")])
def test_validacao_do_pedido(montar, chave, tipo, viagem_id):
    assert analisar(montar(), cabecalho(chave), tipo=tipo, viagem_id=viagem_id).status_code == 422


def test_limite_diario(montar, chave):
    cliente = montar(planejador=planejador_falso(respostas_do_modelo(com_busca=False) * 2), limitador=LimitadorDiario(por_dia=1))
    assert analisar(cliente, cabecalho(chave)).status_code == 200
    resposta = analisar(cliente, cabecalho(chave))
    assert resposta.status_code == 429
    assert "24 horas" in resposta.json()["detail"]


def test_falha_do_modelo_vira_evento_de_erro_e_libera_o_limite(montar, chave):
    cliente = montar(planejador=planejador_falso([AIMessage("sem análise estruturada")] + respostas_do_modelo(com_busca=False)))
    eventos = ler_eventos(analisar(cliente, cabecalho(chave)).text)
    assert eventos[-1] == ("erro", {"mensagem": "Não foi possível concluir a análise."})
    assert [nome for nome, _ in ler_eventos(analisar(cliente, cabecalho(chave)).text)][-1] == "fim"  # a trava da primeira foi liberada


def test_cors_libera_o_portal(montar):
    origem = "https://viagens.migliorinlabs.cloud"
    resposta = montar().options(f"/v2/viagens/{VIAGEM_ID}/analise", headers={"Origin": origem, "Access-Control-Request-Method": "POST"})
    assert resposta.headers.get("access-control-allow-origin") == origem


def test_resultado_traz_propostas_gravadas_com_id(montar, chave):
    viagens = ViagensEmMemoria({VIAGEM_ID: copy.deepcopy(VIAGEM)})
    eventos = ler_eventos(analisar(montar(viagens=viagens), cabecalho(chave)).text)
    resultado = dict(eventos)["resultado"]
    assert [i["titulo"] for i in resultado["itens"]] == [i["titulo"] for i in ANALISE["itens"]]
    assert all(i["id"] and i["situacao"] == "pendente" and i["tipo"] == "tarefa" and i["origem"] == "revisao" for i in resultado["itens"])
    assert resultado["repetidas"] == 0
    assert len(viagens.viagens[VIAGEM_ID]["propostas"]) == 2


def test_proposta_ja_registrada_nao_volta(montar, chave):
    viagem = copy.deepcopy(VIAGEM)
    viagem["propostas"] = [{"titulo": "reservar hotel para 12/03!", "situacao": "descartada"}]
    eventos = ler_eventos(analisar(montar(viagens=ViagensEmMemoria({VIAGEM_ID: viagem})), cabecalho(chave)).text)
    resultado = dict(eventos)["resultado"]
    assert [i["titulo"] for i in resultado["itens"]] == ["Conferir documento de entrada"]
    assert resultado["repetidas"] == 1


def test_pedido_avisa_propostas_descartadas_e_pendentes():
    viagem = {**VIAGEM, "propostas": [{"titulo": "Comprar adaptador", "situacao": "descartada"}, {"titulo": "Seguro", "situacao": "pendente"}]}
    texto = pedido_de_analise("revisao", viagem, date(2026, 12, 18))
    assert "- proposta descartada pela família: Comprar adaptador" in texto
    assert "- proposta ainda pendente: Seguro" in texto


def test_chave_ignora_acento_caixa_e_pontuacao():
    assert chave_titulo("Reservar Hotél, já!") == chave_titulo("reservar hotel ja") == "reservar hotel ja"
    itens = [{"titulo": "A"}, {"titulo": "a."}, {"titulo": "B"}, {"titulo": "  "}]
    assert [i["titulo"] for i in novas_propostas(itens, [{"titulo": "b"}])] == ["A"]
