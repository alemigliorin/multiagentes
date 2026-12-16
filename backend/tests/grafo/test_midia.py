import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from api_v2.conversas import ConversasEmMemoria
from dados.midias import BUCKET, LIMITE_ARQUIVO, SQL_BUCKET, TIPOS_PERMITIDOS, MidiasEmMemoria
from dados.transcricoes import TranscricoesEmMemoria
from grafo.contexto import Contexto
from grafo.especialistas.base import criar_especialista
from grafo.ferramentas.midia import SEM_CHAVE, SEM_LOGIN, ferramentas_midia
from grafo.midia.armazem import ArmazemEmMemoria
from grafo.midia.gerador import EstadoVideo
from grafo.midia.transcritor import LIMITE_ARQUIVO as LIMITE_TRANSCRICAO
from servidor_v2 import criar_app
from tests.api_v2.tokens import USUARIO_A, USUARIO_B, ChaveTeste, verificador_de_teste
from tests.grafo.conftest import ModeloFalso


class GeradorFalso:
    def __init__(self):
        self.consultas = 0
        self.video_pronto_na = 2

    async def imagem(self, prompt, proporcao):
        return b"PNG:" + prompt.encode()

    async def iniciar_video(self, prompt, proporcao):
        return "operations/123"

    async def estado_video(self, operacao):
        self.consultas += 1
        return EstadoVideo(pronto=True, conteudo=b"MP4") if self.consultas >= self.video_pronto_na else EstadoVideo(pronto=False)


def chamadas(*pares) -> list[AIMessage]:
    return [AIMessage("", tool_calls=[{"name": nome, "args": args, "id": f"c{i}"}]) for i, (nome, args) in enumerate(pares)] + [AIMessage("fim")]


async def executar(ferramentas, pares, usuario="a", sessao="jwt-de-teste"):
    agente = criar_especialista("criador_midia", ferramentas, ModeloFalso(responses=chamadas(*pares)))
    resultado = await agente.ainvoke({"messages": [HumanMessage("x")]}, context=Contexto(usuario_id=usuario, token=sessao))
    return [m.content for m in resultado["messages"] if m.type == "tool"]


@pytest.fixture
def servicos():
    return MidiasEmMemoria(), ArmazemEmMemoria(), GeradorFalso()


async def test_gera_imagem_na_pasta_do_usuario(servicos):
    midias, armazem, gerador = servicos

    [saida] = await executar(ferramentas_midia(midias, armazem, gerador), [("gerar_imagem", {"prompt": "a cat", "proporcao": "9:16"})])

    [caminho] = armazem.arquivos
    assert caminho.startswith("a/") and caminho.endswith(".png")
    assert armazem.arquivos[caminho] == (b"PNG:a cat", "image/png")
    assert saida == f"![Imagem gerada](https://armazem.teste/{caminho}?token=assinado)"
    assert [m["estado"] for m in await midias.listar("a")] == ["pronta"]


async def test_video_fica_pronto_depois_de_consultas(servicos):
    midias, armazem, gerador = servicos
    ferramentas = ferramentas_midia(midias, armazem, gerador)

    [inicio] = await executar(ferramentas, [("gerar_video", {"prompt": "waves"})])
    midia_id = inicio.split("ID do vídeo: ")[1].split(".")[0]
    consulta = ("consultar_status_video", {"id_video": midia_id})
    [ainda, pronto, de_novo] = await executar(ferramentas, [consulta, consulta, consulta])

    assert "ainda está sendo gerado" in ainda
    assert pronto.startswith("[Vídeo gerado](https://armazem.teste/a/") and pronto == de_novo
    assert gerador.consultas == 2


async def test_video_de_outro_usuario_nao_aparece(servicos):
    midias, armazem, gerador = servicos
    ferramentas = ferramentas_midia(midias, armazem, gerador)
    [inicio] = await executar(ferramentas, [("gerar_video", {"prompt": "waves"})])
    midia_id = inicio.split("ID do vídeo: ")[1].split(".")[0]

    [saida] = await executar(ferramentas, [("consultar_status_video", {"id_video": midia_id})], usuario="b")

    assert saida == f"Vídeo {midia_id} não encontrado."


async def test_sem_chave_do_google_ou_sem_login(servicos):
    midias, armazem, gerador = servicos

    [sem_chave] = await executar(ferramentas_midia(midias, armazem, None), [("gerar_imagem", {"prompt": "x"})])
    [sem_login] = await executar(ferramentas_midia(midias, armazem, gerador), [("gerar_imagem", {"prompt": "x"})], sessao=None)

    assert (sem_chave, sem_login) == (SEM_CHAVE, SEM_LOGIN)
    assert armazem.arquivos == {}


def test_bucket_e_privado_e_politica_limita_a_pasta_do_usuario():
    assert f"values ('{BUCKET}', '{BUCKET}', false, {LIMITE_ARQUIVO}, array{TIPOS_PERMITIDOS!r})" in SQL_BUCKET
    assert "(storage.foldername(name))[1] = auth.uid()::text" in SQL_BUCKET


class TranscritorFalso:
    def __init__(self, texto="Fala do criador"):
        self.texto = texto

    async def transcrever(self, nome, conteudo):
        return self.texto


@pytest.fixture
def chave():
    return ChaveTeste()


def montar(criar_grafo, chave, transcritor=None):
    midias, armazem, transcricoes = MidiasEmMemoria(), ArmazemEmMemoria(), TranscricoesEmMemoria()
    app = criar_app(
        criar_grafo(AIMessage("ok")),
        conversas=ConversasEmMemoria(),
        verificador=verificador_de_teste(chave),
        midias=midias,
        armazem=armazem,
        transcricoes=transcricoes,
        transcritor=transcritor or TranscritorFalso(),
    )
    return app, midias, armazem


def test_lista_midia_do_usuario_com_links(criar_grafo, chave):
    app, midias, armazem = montar(criar_grafo, chave)
    armazem.arquivos[f"{USUARIO_A}/x.png"] = (b"", "image/png")

    async def preparar():
        await midias.criar(USUARIO_A, "imagem", "gato", "pronta", caminho=f"{USUARIO_A}/x.png")
        await midias.criar(USUARIO_A, "video", "ondas", "processando", operacao="operations/1")
        await midias.criar(USUARIO_B, "imagem", "segredo", "pronta", caminho=f"{USUARIO_B}/y.png")

    import asyncio

    asyncio.run(preparar())
    with TestClient(app) as cliente:
        resposta = cliente.get("/v2/midia", headers={"Authorization": f"Bearer {chave.token()}"}).json()["midias"]

    assert {(m["prompt"], m["estado"], m["url"]) for m in resposta} == {
        ("gato", "pronta", f"https://armazem.teste/{USUARIO_A}/x.png?token=assinado"),
        ("ondas", "processando", None),
    }
    assert all("caminho" not in m and "operacao" not in m for m in resposta)


def enviar_video(cliente, chave, conteudo=b"video", nome="reels.mp4", criador="Jeff Nippard"):
    return cliente.post(
        "/v2/transcricoes",
        data={"criador": criador},
        files={"arquivo": (nome, conteudo, "video/mp4")},
        headers={"Authorization": f"Bearer {chave.token()}"},
    )


def test_transcreve_video_e_guarda_so_o_texto(criar_grafo, chave):
    app, _, armazem = montar(criar_grafo, chave)
    with TestClient(app) as cliente:
        resposta = enviar_video(cliente, chave)
        criadores = cliente.get("/v2/transcricoes", headers={"Authorization": f"Bearer {chave.token()}"}).json()

    assert resposta.status_code == 201
    assert resposta.json() == {"criador": "jeff_nippard", "video": "reels.mp4", "caracteres": 15}
    assert criadores == {"criadores": {"jeff_nippard": 1}}
    assert armazem.arquivos == {}


@pytest.mark.parametrize(
    ("kwargs", "status"),
    [({"nome": "apresentacao.pdf"}, 400), ({"conteudo": b"0" * (LIMITE_TRANSCRICAO + 1)}, 413), ({"criador": ""}, 422)],
    ids=["formato", "grande-demais", "sem-criador"],
)
def test_transcricao_recusada(criar_grafo, chave, kwargs, status):
    app, _, _ = montar(criar_grafo, chave)
    with TestClient(app) as cliente:
        assert enviar_video(cliente, chave, **kwargs).status_code == status


def test_video_sem_fala(criar_grafo, chave):
    app, _, _ = montar(criar_grafo, chave, TranscritorFalso(texto=""))
    with TestClient(app) as cliente:
        assert enviar_video(cliente, chave).status_code == 422
