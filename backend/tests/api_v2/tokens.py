"""Tokens de teste assinados com uma chave EC gerada na hora (mesmo formato dos tokens do Supabase)."""

import time
from types import SimpleNamespace

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from api_v2.autenticacao import VerificadorToken

URL_SUPABASE = "https://projeto-teste.supabase.co"
EMISSOR = f"{URL_SUPABASE}/auth/v1"
USUARIO_A = "11111111-1111-1111-1111-111111111111"
USUARIO_B = "22222222-2222-2222-2222-222222222222"


class ChaveTeste:
    def __init__(self):
        self.privada = ec.generate_private_key(ec.SECP256R1())

    def token(self, sub: str = USUARIO_A, **alteracoes) -> str:
        agora = int(time.time())
        dados = {
            "sub": sub,
            "email": "teste@exemplo.com",
            "aud": "authenticated",
            "iss": EMISSOR,
            "iat": agora,
            "exp": agora + 3600,
            "app_metadata": {"apps": ["multiagentes"]},
        }
        dados.update(alteracoes)
        dados = {k: v for k, v in dados.items() if v is not None}
        return jwt.encode(dados, self.privada, algorithm="ES256", headers={"kid": "teste"})


class JwksFalso:
    """Substitui a busca das chaves públicas no Supabase."""

    def __init__(self, chave: ChaveTeste):
        self.publica = chave.privada.public_key()

    def get_signing_key_from_jwt(self, token: str):
        return SimpleNamespace(key=self.publica)


def verificador_de_teste(chave: ChaveTeste) -> VerificadorToken:
    return VerificadorToken(URL_SUPABASE, cliente_jwks=JwksFalso(chave))
