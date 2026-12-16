import pytest
from langchain_core.messages import AIMessage, HumanMessage

import grafo.orquestrador as grafo_mod
from grafo.orquestrador import Contexto
from tests.grafo.conftest import chamada_pesquisador

pytestmark = pytest.mark.asyncio

CONFIG = {"configurable": {"thread_id": "t1"}}


async def test_delega_ao_pesquisador_e_consolida(criar_grafo):
    grafo = criar_grafo(chamada_pesquisador("cotação do dólar"), AIMessage("O dólar está em R$ 5,00."))

    resultado = await grafo.ainvoke({"messages": [HumanMessage("Qual a cotação do dólar?")]}, CONFIG)

    tipos = [m.type for m in resultado["messages"]]
    assert tipos == ["human", "ai", "tool", "ai"]
    assert resultado["messages"][2].content == "Dólar a R$ 5,00 (fonte: BCB)."
    assert resultado["messages"][-1].text == "O dólar está em R$ 5,00."


async def test_troca_de_modelo_por_conversa(criar_grafo, monkeypatch):
    usados = []
    grafo = criar_grafo(AIMessage("Olá!"))
    original = grafo_mod.obter_modelo
    monkeypatch.setattr(grafo_mod, "obter_modelo", lambda modelo_id: usados.append(modelo_id) or original(modelo_id))

    await grafo.ainvoke({"messages": [HumanMessage("Oi")]}, CONFIG, context=Contexto(modelo="claude-sonnet-5-5"))

    assert usados == ["claude-sonnet-5-5"]


async def test_responde_sem_delegar(criar_grafo):
    grafo = criar_grafo(AIMessage("Olá!"))

    resultado = await grafo.ainvoke({"messages": [HumanMessage("Oi")]}, CONFIG)

    assert [m.type for m in resultado["messages"]] == ["human", "ai"]


async def test_memoria_mantem_a_conversa(criar_grafo):
    grafo = criar_grafo(AIMessage("Primeira resposta."), AIMessage("Segunda resposta."))

    await grafo.ainvoke({"messages": [HumanMessage("Primeira")]}, CONFIG)
    resultado = await grafo.ainvoke({"messages": [HumanMessage("Segunda")]}, CONFIG)

    assert [m.text for m in resultado["messages"]] == ["Primeira", "Primeira resposta.", "Segunda", "Segunda resposta."]


async def test_conversas_separadas_nao_se_misturam(criar_grafo):
    grafo = criar_grafo(AIMessage("A"), AIMessage("B"))

    await grafo.ainvoke({"messages": [HumanMessage("conversa 1")]}, {"configurable": {"thread_id": "c1"}})
    resultado = await grafo.ainvoke({"messages": [HumanMessage("conversa 2")]}, {"configurable": {"thread_id": "c2"}})

    assert [m.text for m in resultado["messages"]] == ["conversa 2", "B"]


async def test_falha_do_pesquisador_vira_resposta(criar_grafo):
    class PesquisadorQuebrado:
        async def ainvoke(self, *args, **kwargs):
            raise RuntimeError("fora do ar")

    grafo = criar_grafo(chamada_pesquisador("x"), AIMessage("Não consegui pesquisar."), pesquisador=PesquisadorQuebrado())

    resultado = await grafo.ainvoke({"messages": [HumanMessage("pesquise x")]}, CONFIG)

    assert resultado["messages"][2].content == "O Pesquisador falhou ao executar a tarefa."
