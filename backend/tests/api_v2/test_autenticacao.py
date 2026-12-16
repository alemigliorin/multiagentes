import time

import jwt
import pytest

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


@pytest.mark.parametrize(
    "alteracoes",
    [
        {"exp": int(time.time()) - 10},
        {"aud": "anon"},
        {"iss": "https://outro-projeto.supabase.co/auth/v1"},
        {"sub": None},
        {"exp": None},
    ],
    ids=["expirado", "publico-errado", "outro-projeto", "sem-usuario", "sem-validade"],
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
