"""Busca na web: Tavily com limite de tempo e DuckDuckGo como reserva."""

import asyncio
import logging

from ddgs import DDGS
from langchain.tools import tool
from tavily import AsyncTavilyClient

from config.settings import settings

log = logging.getLogger(__name__)

MAX_RESULTADOS = 5


def _formatar_tavily(resposta: dict) -> str:
    partes = []
    if resposta.get("answer"):
        partes.append(f"Resumo: {resposta['answer']}\n")
    for i, r in enumerate(resposta.get("results", []), 1):
        partes.append(f"[{i}] {r.get('title', '')}\nLink: {r.get('url', '')}\nTrecho: {r.get('content', '')}\n")
    return "\n".join(partes) or "Nenhum resultado encontrado."


def _duckduckgo(consulta: str) -> str:
    try:
        resultados = DDGS().text(consulta, max_results=MAX_RESULTADOS)
    except Exception as e:
        log.error("DuckDuckGo falhou para %r: %s", consulta, e)
        return "A busca na web falhou (Tavily e DuckDuckGo indisponíveis)."
    if not resultados:
        return f"Nenhum resultado encontrado para '{consulta}'."
    partes = ["Resultados (DuckDuckGo):"]
    for i, r in enumerate(resultados, 1):
        partes.append(f"[{i}] {r.get('title', '')}\nLink: {r.get('href', '')}\nTrecho: {r.get('body', '')}\n")
    return "\n".join(partes)


async def buscar(consulta: str, profundidade: str, timeout: float) -> str:
    if settings.TAVILY_API_KEY:
        try:
            cliente = AsyncTavilyClient(api_key=settings.TAVILY_API_KEY)
            resposta = await asyncio.wait_for(
                cliente.search(consulta, search_depth=profundidade, max_results=MAX_RESULTADOS, include_answer=True),
                timeout=timeout,
            )
            return _formatar_tavily(resposta)
        except Exception as e:
            log.warning("Tavily (%s) falhou para %r, usando DuckDuckGo: %r", profundidade, consulta, e)
    return await asyncio.to_thread(_duckduckgo, consulta)


@tool
async def busca_rapida(consulta: str) -> str:
    """Busca rápida na web. Use como padrão para fatos, notícias, cotações e dados do dia."""
    return await buscar(consulta, "basic", settings.TAVILY_TIMEOUT_RAPIDA)


@tool
async def busca_profunda(consulta: str) -> str:
    """Busca profunda e mais lenta. Use só quando pedirem pesquisa profunda, análise de concorrentes ou material para criação de conteúdo."""
    return await buscar(consulta, "advanced", settings.TAVILY_TIMEOUT_PROFUNDA)
