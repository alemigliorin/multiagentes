import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from servidor_v2 import criar_app
from tests.grafo.conftest import chamada_pesquisador


def ler_eventos(texto: str) -> list[tuple[str, dict]]:
    eventos = []
    for bloco in texto.replace("\r\n", "\n").strip().split("\n\n"):
        linhas = dict(linha.split(": ", 1) for linha in bloco.split("\n") if ": " in linha)
        eventos.append((linhas["event"], json.loads(linhas["data"])))
    return eventos


@pytest.fixture
def cliente(criar_grafo):
    grafo = criar_grafo(chamada_pesquisador("cotação do dólar"), AIMessage("O dólar está em R$ 5,00."))
    with TestClient(criar_app(grafo)) as c:
        yield c


def test_chat_transmite_eventos_na_ordem(cliente):
    resposta = cliente.post("/v2/chat", json={"mensagem": "Qual a cotação do dólar?", "conversa_id": "c1"})

    assert resposta.status_code == 200
    eventos = ler_eventos(resposta.text)
    nomes = [nome for nome, _ in eventos]
    assert nomes[0] == "inicio" and nomes[-1] == "fim"
    assert nomes.index("delegacao_inicio") < nomes.index("delegacao_fim") < nomes.index("texto")
    assert eventos[0][1] == {"conversa_id": "c1", "modelo": "gpt-5.4-mini"}
    assert "".join(d["conteudo"] for n, d in eventos if n == "texto") == "O dólar está em R$ 5,00."


def test_chat_cria_conversa_quando_nao_informada(cliente):
    eventos = ler_eventos(cliente.post("/v2/chat", json={"mensagem": "Oi"}).text)

    assert eventos[0][1]["conversa_id"]


def test_modelo_invalido_retorna_400(cliente):
    resposta = cliente.post("/v2/chat", json={"mensagem": "Oi", "modelo": "gpt-5-mini"})

    assert resposta.status_code == 400


def test_mensagem_vazia_retorna_422(cliente):
    assert cliente.post("/v2/chat", json={"mensagem": ""}).status_code == 422


def test_historico_da_conversa(cliente):
    cliente.post("/v2/chat", json={"mensagem": "Qual a cotação do dólar?", "conversa_id": "c1"})

    resposta = cliente.get("/v2/conversas/c1")

    assert resposta.status_code == 200
    assert resposta.json()["mensagens"] == [
        {"papel": "usuario", "conteudo": "Qual a cotação do dólar?"},
        {"papel": "assistente", "conteudo": "O dólar está em R$ 5,00."},
    ]


def test_conversa_inexistente_retorna_404(cliente):
    assert cliente.get("/v2/conversas/nao-existe").status_code == 404
