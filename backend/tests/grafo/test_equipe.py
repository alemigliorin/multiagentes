import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from dados.transcricoes import TranscricoesEmMemoria, normalizar_criador
from grafo.contexto import Contexto
from grafo.equipe import EQUIPE
from grafo.especialistas.base import criar_especialista
from grafo.ferramentas.transcricoes import ferramentas_transcricoes
from scripts.migracoes.importar_transcricoes import ler_arquivo
from tests.grafo.conftest import ModeloFalso


def chamada(nome: str, **args) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": nome, "args": args, "id": f"id-{nome}"}])


async def test_orquestrador_tem_uma_ferramenta_por_especialista(criar_grafo):
    grafo = criar_grafo(AIMessage("ok"))

    ferramentas = set(grafo.nodes["tools"].bound.tools_by_name)

    assert ferramentas == {f"acionar_{e.nome}" for e in EQUIPE}
    assert {"acionar_pesquisador", "acionar_copywriter", "acionar_juridico", "acionar_criador_experts"} <= ferramentas


async def test_delegacao_ao_copywriter(criar_grafo):
    grafo = criar_grafo(chamada("acionar_copywriter", tarefa="roteiro sobre café"), AIMessage("Roteiro entregue."))

    resultado = await grafo.ainvoke({"messages": [HumanMessage("Escreva um reels sobre café")]}, {"configurable": {"thread_id": "t"}})

    assert resultado["messages"][2].name == "acionar_copywriter"
    assert resultado["messages"][-1].text == "Roteiro entregue."


@pytest.fixture
async def transcricoes():
    repo = TranscricoesEmMemoria()
    await repo.adicionar("a", "Jeff Nippard", "v1.mp4", "Roteiro um do Jeff")
    await repo.adicionar("a", "jeff nippard", "v2.mp4", "Roteiro dois do Jeff")
    await repo.adicionar("a", "kallaway", "v3.mp4", "Roteiro do Kallaway")
    await repo.adicionar("b", "outro", "v4.mp4", "Roteiro de outro usuário")
    return repo


async def test_repositorio_normaliza_e_separa_usuarios(transcricoes):
    assert normalizar_criador("Jeff Nippard!") == "jeff_nippard"
    assert await transcricoes.criadores("a") == {"jeff_nippard": 2, "kallaway": 1}
    assert await transcricoes.do_criador("a", "Jeff Nippard") == ["Roteiro um do Jeff", "Roteiro dois do Jeff"]
    assert await transcricoes.do_criador("a", "outro") == []


async def test_copywriter_usa_so_as_transcricoes_do_usuario(transcricoes):
    modelo = ModeloFalso(responses=[chamada("listar_criadores"), chamada("roteiros_do_criador", criador="jeff_nippard"), AIMessage("feito")])
    copywriter = criar_especialista("copywriter", ferramentas_transcricoes(transcricoes), modelo)

    resultado = await copywriter.ainvoke({"messages": [HumanMessage("modele o Jeff")]}, context=Contexto(usuario_id="a"))

    saidas = [m.content for m in resultado["messages"] if m.type == "tool"]
    assert "jeff_nippard (2 roteiros)" in saidas[0] and "outro" not in saidas[0]
    assert "Roteiro 1\nRoteiro um do Jeff" in saidas[1] and "Roteiro 2\nRoteiro dois do Jeff" in saidas[1]


async def test_criador_inexistente_lista_os_disponiveis(transcricoes):
    modelo = ModeloFalso(responses=[chamada("roteiros_do_criador", criador="ninguem"), AIMessage("feito")])
    copywriter = criar_especialista("copywriter", ferramentas_transcricoes(transcricoes), modelo)

    resultado = await copywriter.ainvoke({"messages": [HumanMessage("x")]}, context=Contexto(usuario_id="a"))

    assert resultado["messages"][2].content == "Criador 'ninguem' não encontrado. Disponíveis: jeff_nippard, kallaway."


def test_leitura_do_arquivo_antigo(tmp_path):
    arquivo = tmp_path / "t.json"
    arquivo.write_text(json.dumps({"jeff": [{"arquivo": "1.mp4", "transcricao": " texto "}, {"arquivo": "2.mp4", "transcricao": ""}]}), encoding="utf-8")

    assert ler_arquivo(arquivo) == [("jeff", "1.mp4", "texto")]
