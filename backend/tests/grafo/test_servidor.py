import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from api_v2.conversas import ConversasEmMemoria
from api_v2.limites import LimitadorUso
from main import criar_app
from tests.api_v2.tokens import USUARIO_B, ChaveTeste, verificador_de_teste
from tests.grafo.conftest import chamada_pesquisador

PERGUNTA = "Qual a cotação do dólar?"
RESPOSTA = "O dólar está em R$ 5,00."


def ler_eventos(texto: str) -> list[tuple[str, dict]]:
    eventos = []
    for bloco in texto.replace("\r\n", "\n").strip().split("\n\n"):
        linhas = dict(linha.split(": ", 1) for linha in bloco.split("\n") if ": " in linha)
        eventos.append((linhas["event"], json.loads(linhas["data"])))
    return eventos


@pytest.fixture
def chave():
    return ChaveTeste()


@pytest.fixture
def usuario_a(chave):
    return {"Authorization": f"Bearer {chave.token()}"}


@pytest.fixture
def usuario_b(chave):
    return {"Authorization": f"Bearer {chave.token(sub=USUARIO_B)}"}


@pytest.fixture
def montar_cliente(criar_grafo, chave):
    clientes = []

    def _montar(limitador=None):
        grafo = criar_grafo(chamada_pesquisador("cotação do dólar"), AIMessage(RESPOSTA))
        app = criar_app(grafo, conversas=ConversasEmMemoria(), verificador=verificador_de_teste(chave), limitador=limitador)
        cliente = TestClient(app)
        cliente.__enter__()
        clientes.append(cliente)
        return cliente

    yield _montar
    for cliente in clientes:
        cliente.__exit__(None, None, None)


@pytest.fixture
def cliente(montar_cliente):
    return montar_cliente()


def conversar(cliente, cabecalhos, conversa_id="c1", mensagem=PERGUNTA):
    return cliente.post("/v2/chat", json={"mensagem": mensagem, "conversa_id": conversa_id}, headers=cabecalhos)


def test_health_e_publico(cliente):
    assert cliente.get("/health").status_code == 200


def test_health_informa_a_versao_da_imagem(cliente, monkeypatch):
    monkeypatch.setenv("VERSAO", "abc1234")
    assert cliente.get("/health").json() == {"status": "ok", "versao": "abc1234"}


@pytest.mark.parametrize(
    ("metodo", "rota"),
    [("get", "/v2/modelos"), ("post", "/v2/chat"), ("get", "/v2/conversas"), ("get", "/v2/conversas/c1"), ("delete", "/v2/conversas/c1")],
)
def test_rotas_exigem_token(cliente, metodo, rota):
    kwargs = {"json": {"mensagem": "oi"}} if metodo == "post" else {}

    assert getattr(cliente, metodo)(rota, **kwargs).status_code == 401
    assert getattr(cliente, metodo)(rota, headers={"Authorization": "Bearer invalido"}, **kwargs).status_code == 401


def test_token_de_outra_chave_e_recusado(cliente):
    assert cliente.get("/v2/modelos", headers={"Authorization": f"Bearer {ChaveTeste().token()}"}).status_code == 401


def test_conta_sem_permissao_do_multiagentes_recebe_403(cliente, chave):
    token = chave.token(app_metadata={"apps": ["viagens"]})
    resposta = cliente.get("/v2/modelos", headers={"Authorization": f"Bearer {token}"})

    assert resposta.status_code == 403
    assert resposta.json() == {"detail": "Sua conta não tem acesso ao Multiagentes."}


def test_chat_transmite_eventos_na_ordem(cliente, usuario_a):
    resposta = conversar(cliente, usuario_a)

    assert resposta.status_code == 200
    eventos = ler_eventos(resposta.text)
    nomes = [nome for nome, _ in eventos]
    assert nomes[0] == "inicio" and nomes[-1] == "fim"
    assert nomes.index("delegacao_inicio") < nomes.index("delegacao_fim") < nomes.index("texto")
    assert eventos[0][1] == {"conversa_id": "c1", "modelo": "gpt-5.4-mini"}
    assert "".join(d["conteudo"] for n, d in eventos if n == "texto") == RESPOSTA


def test_chat_cria_conversa_quando_nao_informada(cliente, usuario_a):
    eventos = ler_eventos(cliente.post("/v2/chat", json={"mensagem": "Oi"}, headers=usuario_a).text)

    assert eventos[0][1]["conversa_id"]


@pytest.mark.parametrize(
    ("corpo", "status"),
    [({"mensagem": "Oi", "modelo": "gpt-5-mini"}, 400), ({"mensagem": ""}, 422), ({"mensagem": "Oi", "conversa_id": "a:b"}, 422)],
    ids=["modelo-invalido", "mensagem-vazia", "id-com-caractere-proibido"],
)
def test_validacao_do_pedido(cliente, usuario_a, corpo, status):
    assert cliente.post("/v2/chat", json=corpo, headers=usuario_a).status_code == status


def test_historico_da_propria_conversa(cliente, usuario_a):
    conversar(cliente, usuario_a)

    resposta = cliente.get("/v2/conversas/c1", headers=usuario_a)

    assert resposta.status_code == 200
    assert resposta.json()["mensagens"] == [{"papel": "usuario", "conteudo": PERGUNTA}, {"papel": "assistente", "conteudo": RESPOSTA}]


def test_outro_usuario_nao_ve_a_conversa(cliente, usuario_a, usuario_b):
    conversar(cliente, usuario_a)

    assert cliente.get("/v2/conversas/c1", headers=usuario_b).status_code == 404
    assert cliente.get("/v2/conversas", headers=usuario_b).json() == {"conversas": []}


def test_mesmo_id_de_conversa_nao_mistura_usuarios(cliente, usuario_a, usuario_b):
    conversar(cliente, usuario_a)
    conversar(cliente, usuario_b, mensagem="Pergunta do B")

    historico_a = cliente.get("/v2/conversas/c1", headers=usuario_a).json()["mensagens"]
    historico_b = cliente.get("/v2/conversas/c1", headers=usuario_b).json()["mensagens"]

    assert [m["conteudo"] for m in historico_a] == [PERGUNTA, RESPOSTA]
    assert [m["conteudo"] for m in historico_b] == ["Pergunta do B", RESPOSTA]


def test_lista_so_as_proprias_conversas(cliente, usuario_a, usuario_b):
    conversar(cliente, usuario_a, "c1")
    conversar(cliente, usuario_a, "c2", "Segunda conversa")
    conversar(cliente, usuario_b, "c3", "Conversa do B")

    conversas = cliente.get("/v2/conversas", headers=usuario_a).json()["conversas"]

    assert {c["conversa_id"]: c["titulo"] for c in conversas} == {"c1": PERGUNTA, "c2": "Segunda conversa"}


def test_apagar_conversa(cliente, usuario_a, usuario_b):
    conversar(cliente, usuario_a)

    assert cliente.delete("/v2/conversas/c1", headers=usuario_b).status_code == 404
    assert cliente.get("/v2/conversas/c1", headers=usuario_a).status_code == 200

    assert cliente.delete("/v2/conversas/c1", headers=usuario_a).status_code == 204
    assert cliente.get("/v2/conversas/c1", headers=usuario_a).status_code == 404
    assert cliente.delete("/v2/conversas/c1", headers=usuario_a).status_code == 404


def test_limite_de_mensagens(montar_cliente, usuario_a, usuario_b):
    cliente = montar_cliente(LimitadorUso(por_minuto=1))

    assert conversar(cliente, usuario_a).status_code == 200
    resposta = conversar(cliente, usuario_a)
    assert resposta.status_code == 429
    assert "por minuto" in resposta.json()["detail"]
    assert conversar(cliente, usuario_b).status_code == 200


def test_cors_libera_so_origens_configuradas(cliente):
    def preflight(origem):
        return cliente.options("/v2/chat", headers={"Origin": origem, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization"})

    assert preflight("http://localhost:3000").headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in preflight("https://site-malicioso.com").headers
