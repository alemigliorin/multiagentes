import time

import jwt
import pytest

from api_v2.autenticacao import SemAcesso
from tests.api_v2.tokens import USUARIO_A, ChaveTeste, verificador_de_teste


@pytest.fixture
def chave():
    return ChaveTeste()


@pytest.fixture
def verificador(chave):
    return verificador_de_teste(chave)


def test_token_valido_identifica_o_usuario(chave, verificador):
    usuario = verificador.verificar(chave.token())

    assert usuario.id == USUARIO_A
    assert usuario.email == "teste@exemplo.com"


def test_tolera_pequena_diferenca_de_relogio(chave, verificador):
    agora = int(time.time())

    assert verificador.verificar(chave.token(iat=agora + 10, nbf=agora + 10)).id == USUARIO_A


@pytest.mark.parametrize(
    "alteracoes",
    [
        {"exp": int(time.time()) - 60},
        {"nbf": int(time.time()) + 120},
        {"aud": "anon"},
        {"iss": "https://outro-projeto.supabase.co/auth/v1"},
        {"sub": None},
        {"exp": None},
    ],
    ids=["expirado", "ainda-nao-valido", "publico-errado", "outro-projeto", "sem-usuario", "sem-validade"],
)
def test_token_recusado(chave, verificador, alteracoes):
    with pytest.raises(jwt.PyJWTError):
        verificador.verificar(chave.token(**alteracoes))


def test_assinatura_de_outra_chave_e_recusada(verificador):
    with pytest.raises(jwt.PyJWTError):
        verificador.verificar(ChaveTeste().token())


def test_token_com_segredo_compartilhado_e_recusado(verificador):
    token = jwt.encode({"sub": USUARIO_A, "aud": "authenticated", "exp": int(time.time()) + 60}, "segredo-qualquer-com-tamanho-suficiente", algorithm="HS256")

    with pytest.raises(jwt.PyJWTError):
        verificador.verificar(token)


def test_texto_qualquer_e_recusado(verificador):
    with pytest.raises(jwt.PyJWTError):
        verificador.verificar("nao-e-um-token")


@pytest.mark.parametrize(
    "app_metadata",
    [None, {}, {"apps": []}, {"apps": ["viagens"]}],
    ids=["sem-app-metadata", "vazio", "nenhum-app", "so-viagens"],
)
def test_conta_sem_permissao_do_multiagentes_e_recusada(chave, verificador, app_metadata):
    with pytest.raises(SemAcesso):
        verificador.verificar(chave.token(app_metadata=app_metadata))


def test_conta_com_mais_de_um_app_e_aceita(chave, verificador):
    assert verificador.verificar(chave.token(app_metadata={"apps": ["viagens", "multiagentes"]})).id == USUARIO_A


def test_permissao_e_conferida_por_app(chave, verificador):
    so_viagens = chave.token(app_metadata={"apps": ["viagens"]})
    usuario = verificador.verificar(so_viagens, "viagens")
    assert usuario.claims["app_metadata"] == {"apps": ["viagens"]}  # repassadas ao Postgres para o RLS
    with pytest.raises(SemAcesso):
        verificador.verificar(so_viagens)  # o padrão continua sendo o Multiagentes
    with pytest.raises(SemAcesso):
        verificador.verificar(chave.token(), "viagens")
