"""Validação local dos tokens de login do Supabase (assinatura assimétrica, chaves públicas via JWKS)."""

import asyncio
import logging
from dataclasses import dataclass, field

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

log = logging.getLogger(__name__)

ALGORITMOS = ["ES256", "RS256"]
PUBLICO = "authenticated"
TOLERANCIA_RELOGIO = 30  # segundos: o relógio do Supabase e o do servidor nunca batem exatamente
APP = "multiagentes"  # contas do mesmo Supabase servem a mais de um app; app_metadata.apps diz quais cada uma usa


class SemAcesso(Exception):
    """Token válido, mas a conta não tem permissão para este app."""


@dataclass(frozen=True)
class Usuario:
    id: str
    email: str | None = None
    token: str | None = field(default=None, repr=False, compare=False)  # repassado ao Storage, que aplica as políticas do usuário


class VerificadorToken:
    """Confere assinatura, validade, emissor e público do token emitido pelo Supabase Auth."""

    def __init__(self, supabase_url: str, cliente_jwks=None):
        self.emissor = f"{supabase_url.rstrip('/')}/auth/v1"
        self.cliente_jwks = cliente_jwks or jwt.PyJWKClient(f"{self.emissor}/.well-known/jwks.json", cache_keys=True, lifespan=3600)

    def verificar(self, token: str) -> Usuario:
        chave = self.cliente_jwks.get_signing_key_from_jwt(token).key
        dados = jwt.decode(
            token,
            chave,
            algorithms=ALGORITMOS,
            audience=PUBLICO,
            issuer=self.emissor,
            leeway=TOLERANCIA_RELOGIO,
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
        apps = (dados.get("app_metadata") or {}).get("apps") or []
        if APP not in apps:
            raise SemAcesso(dados["sub"])
        return Usuario(id=dados["sub"], email=dados.get("email"), token=token)


_bearer = HTTPBearer(auto_error=False)


def _nao_autorizado(detalhe: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detalhe, headers={"WWW-Authenticate": "Bearer"})


async def usuario_atual(request: Request, credenciais: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Usuario:
    if credenciais is None:
        raise _nao_autorizado("Token de acesso ausente")
    verificador: VerificadorToken = request.app.state.verificador
    try:
        return await asyncio.to_thread(verificador.verificar, credenciais.credentials)
    except jwt.PyJWKClientConnectionError as e:
        log.error("Não foi possível obter as chaves públicas do Supabase: %s", e)
        raise HTTPException(status_code=503, detail="Serviço de autenticação indisponível") from e
    except jwt.PyJWTError as e:
        log.info("Token recusado: %s", e)
        raise _nao_autorizado("Token inválido ou expirado") from e
    except SemAcesso as e:
        log.info("Conta sem acesso ao %s: %s", APP, e)
        raise HTTPException(status_code=403, detail="Sua conta não tem acesso ao Multiagentes.") from e
