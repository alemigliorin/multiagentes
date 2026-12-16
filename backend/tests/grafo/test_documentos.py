import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from api_v2.conversas import ConversasEmMemoria
from dados.documentos import DocumentosEmMemoria
from grafo.contexto import Contexto
from grafo.documentos import PdfInvalido, dividir_em_trechos, ler_pdf
from grafo.especialistas.base import criar_especialista
from grafo.ferramentas.documentos import ferramentas_documentos
from scripts.migracoes.importar_documentos import escolher_documentos
from servidor_v2 import LIMITE_PDF, criar_app
from tests.api_v2.tokens import USUARIO_A, USUARIO_B, ChaveTeste, verificador_de_teste
from tests.grafo.conftest import ModeloFalso
from tests.grafo.pdf_teste import EmbeddingsFalsos, gerar_pdf


def test_le_texto_de_cada_pagina():
    assert ler_pdf(gerar_pdf("Lucro de 10 bilhoes", "Receita cresceu")) == ["Lucro de 10 bilhoes", "Receita cresceu"]


def test_recusa_arquivo_que_nao_e_pdf():
    with pytest.raises(PdfInvalido):
        ler_pdf(b"nao sou pdf")


def test_divide_paginas_em_trechos_com_sobreposicao():
    palavras = " ".join(f"p{i}" for i in range(1000))
    trechos = dividir_em_trechos([palavras, "", "curta"], tamanho=500, sobreposicao=100)

    assert all(len(t) <= 500 for _, t in trechos)
    assert {p for p, _ in trechos} == {1, 3}
    assert trechos[-1] == (3, "curta")
    primeiro, segundo = trechos[0][1], trechos[1][1]
    assert primeiro[-50:].split()[-1] in segundo


async def test_agente_de_pdf_busca_so_nos_documentos_do_usuario():
    documentos, embeddings = DocumentosEmMemoria(), EmbeddingsFalsos()
    for usuario, texto in [("a", "lucro petrobras quarto trimestre"), ("a", "receita grendene"), ("b", "lucro secreto de outro usuario")]:
        await documentos.adicionar(usuario, f"{texto}.pdf", 1, [(1, texto, await embeddings.aembed_query(texto))])
    modelo = ModeloFalso(responses=[AIMessage("", tool_calls=[{"name": "buscar_nos_documentos", "args": {"consulta": "lucro petrobras"}, "id": "1"}]), AIMessage("ok")])
    agente = criar_especialista("agente_pdf", ferramentas_documentos(documentos, embeddings), modelo)

    resultado = await agente.ainvoke({"messages": [HumanMessage("lucro?")]}, context=Contexto(usuario_id="a"))

    saida = resultado["messages"][2].content
    assert saida.startswith("[lucro petrobras quarto trimestre.pdf, página 1]")
    assert "secreto" not in saida


def test_migracao_descarta_copias_e_prefere_nome_legivel():
    copia = [{"name": "Petrobras 4T25.pdf", "content": "a"}, {"name": "Petrobras 4T25.pdf", "content": "b"}]
    gerada = [{"name": "05f3b3a4-4750-46a3-8310-63d36e25c1ce.pdf", "content": c} for c in ("b", "a")]
    outro = [{"name": "Grendene.pdf", "content": "c"}]

    escolhidos = escolher_documentos(gerada + copia + outro)

    assert set(escolhidos) == {"Petrobras 4T25.pdf", "Grendene.pdf"}


@pytest.fixture
def chave():
    return ChaveTeste()


@pytest.fixture
def cliente(criar_grafo, chave):
    app = criar_app(criar_grafo(AIMessage("ok")), conversas=ConversasEmMemoria(), verificador=verificador_de_teste(chave), documentos=DocumentosEmMemoria(), embeddings=EmbeddingsFalsos())
    with TestClient(app) as c:
        yield c


def enviar(cliente, chave, conteudo, rota="/v2/documentos", usuario=USUARIO_A, nome="relatorio.pdf"):
    return cliente.post(rota, files={"arquivo": (nome, conteudo, "application/pdf")}, headers={"Authorization": f"Bearer {chave.token(sub=usuario)}"})


def test_indexa_lista_e_apaga_documento(cliente, chave):
    a = {"Authorization": f"Bearer {chave.token()}"}
    b = {"Authorization": f"Bearer {chave.token(sub=USUARIO_B)}"}

    resposta = enviar(cliente, chave, gerar_pdf("Lucro de 10 bilhoes", "Receita cresceu"))

    assert resposta.status_code == 201
    documento = resposta.json()
    assert (documento["nome"], documento["paginas"], documento["trechos"]) == ("relatorio.pdf", 2, 2)
    assert [d["nome"] for d in cliente.get("/v2/documentos", headers=a).json()["documentos"]] == ["relatorio.pdf"]
    assert cliente.get("/v2/documentos", headers=b).json() == {"documentos": []}
    assert cliente.delete(f"/v2/documentos/{documento['documento_id']}", headers=b).status_code == 404
    assert cliente.delete(f"/v2/documentos/{documento['documento_id']}", headers=a).status_code == 204
    assert cliente.get("/v2/documentos", headers=a).json() == {"documentos": []}


def test_extrai_texto_sem_indexar(cliente, chave):
    resposta = enviar(cliente, chave, gerar_pdf("Pagina um", "Pagina dois"), rota="/v2/documentos/extrair")

    assert resposta.json() == {"nome": "relatorio.pdf", "texto": "Pagina um\n\nPagina dois", "truncado": False}
    assert cliente.get("/v2/documentos", headers={"Authorization": f"Bearer {chave.token()}"}).json() == {"documentos": []}


@pytest.mark.parametrize(
    ("conteudo", "status"),
    [(b"nao sou pdf", 400), (gerar_pdf(""), 422), (b"%PDF" + b"0" * LIMITE_PDF, 413)],
    ids=["nao-e-pdf", "sem-texto", "grande-demais"],
)
def test_uploads_recusados(cliente, chave, conteudo, status):
    assert enviar(cliente, chave, conteudo).status_code == status


def test_upload_exige_login(cliente):
    assert cliente.post("/v2/documentos", files={"arquivo": ("a.pdf", gerar_pdf("x"), "application/pdf")}).status_code == 401
