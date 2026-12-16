"""Modelos de linguagem aceitos pelo grafo, escolhidos pelo id a cada conversa."""

from functools import cache

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from config.settings import settings

MODELOS: dict[str, str] = {
    "gpt-5.4-mini": "openai",
    "gpt-5.4-nano": "openai",
    "gpt-4o": "openai",
    "gpt-4o-mini": "openai",
    "claude-sonnet-5-5": "anthropic",
    "claude-haiku-5-5": "anthropic",
    "claude-sonnet-4-6": "anthropic",
    "claude-haiku-4-5-20251001": "anthropic",
}

_CHAVES = {
    "openai": lambda: settings.OPENAI_API_KEY,
    "anthropic": lambda: settings.ANTHROPIC_API_KEY,
}


class ModeloInvalido(ValueError):
    pass


def validar_modelo(modelo_id: str) -> str:
    provedor = MODELOS.get(modelo_id)
    if provedor is None:
        raise ModeloInvalido(f"Modelo não suportado: {modelo_id}")
    return provedor


@cache
def obter_modelo(modelo_id: str) -> BaseChatModel:
    provedor = validar_modelo(modelo_id)
    return init_chat_model(modelo_id, model_provider=provedor, api_key=_CHAVES[provedor]())
