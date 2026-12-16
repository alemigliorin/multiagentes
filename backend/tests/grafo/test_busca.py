import pytest

from grafo.ferramentas import busca

pytestmark = pytest.mark.asyncio


async def test_usa_tavily_quando_disponivel(monkeypatch):
    class TavilyFalso:
        def __init__(self, api_key):
            pass

        async def search(self, consulta, **kwargs):
            return {"answer": "R$ 5,00", "results": [{"title": "BCB", "url": "https://bcb.gov.br", "content": "cotação"}]}

    monkeypatch.setattr(busca.settings, "TAVILY_API_KEY", "chave")
    monkeypatch.setattr(busca, "AsyncTavilyClient", TavilyFalso)

    resultado = await busca.buscar("dólar", "basic", timeout=5)

    assert "Resumo: R$ 5,00" in resultado
    assert "https://bcb.gov.br" in resultado


async def test_cai_para_duckduckgo_se_tavily_falhar(monkeypatch):
    class TavilyQuebrado:
        def __init__(self, api_key):
            pass

        async def search(self, consulta, **kwargs):
            raise TimeoutError

    monkeypatch.setattr(busca.settings, "TAVILY_API_KEY", "chave")
    monkeypatch.setattr(busca, "AsyncTavilyClient", TavilyQuebrado)
    monkeypatch.setattr(busca, "_duckduckgo", lambda consulta: f"ddg:{consulta}")

    assert await busca.buscar("dólar", "basic", timeout=5) == "ddg:dólar"


async def test_sem_chave_tavily_usa_duckduckgo(monkeypatch):
    monkeypatch.setattr(busca.settings, "TAVILY_API_KEY", None)
    monkeypatch.setattr(busca, "_duckduckgo", lambda consulta: "ddg")

    assert await busca.buscar("x", "advanced", timeout=5) == "ddg"
