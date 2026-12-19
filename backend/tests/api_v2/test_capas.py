"""Capa sugerida: escolha da foto e rota, com a Wikipédia simulada (nenhuma chamada real)."""

import httpx
import pytest
from fastapi.testclient import TestClient

from api_v2.capas import BuscadorCapa, consultas, serve_de_capa
from main import criar_app
from tests.api_v2.tokens import ChaveTeste, verificador_de_teste


def _pagina(indice, titulo, imagem, largura, altura):
    return {"index": indice, "title": titulo, "pageimage": imagem, "thumbnail": {"source": f"https://upload.wikimedia.org/{imagem}", "width": largura, "height": altura}}


def _cliente(respostas: dict):
    """respostas: host → páginas devolvidas pela busca (a Commons usa imageinfo)."""
    pedidos = []

    def responder(req: httpx.Request):
        pedidos.append((req.url.host, req.url.params.get("gsrsearch")))
        return httpx.Response(200, json={"query": {"pages": {str(i): p for i, p in enumerate(respostas.get(req.url.host, []))}}})

    return httpx.AsyncClient(transport=httpx.MockTransport(responder)), pedidos


def test_consultas_limpa_o_destino():
    assert consultas("Rio de Janeiro (Copacabana, Leme ou Arpoador)") == ["Rio de Janeiro"]
    assert consultas("Gramado e Canela") == ["Gramado e Canela", "Gramado"]
    assert consultas("  ") == []


def test_bandeira_logo_e_foto_em_pe_nao_servem():
    assert serve_de_capa("Cidade_Maravilhosa.jpg", 1600, 854)
    assert not serve_de_capa("Flag_of_Uruguay.svg", 1600, 1066)
    assert not serve_de_capa("Bandeira_do_estado.jpg", 1600, 900)
    assert not serve_de_capa("Retrato.jpg", 1600, 2500)
    assert not serve_de_capa("Pequena.jpg", 400, 200)


@pytest.mark.anyio
async def test_pula_a_bandeira_e_pega_a_foto_seguinte():
    cliente, _ = _cliente({"pt.wikipedia.org": [_pagina(1, "Nova Iorque (estado)", "Flag_of_New_York.svg", 1600, 800), _pagina(2, "Nova Iorque", "Empire.jpg", 1600, 900)]})
    achou = await BuscadorCapa(cliente).sugerir("Nova York")
    assert achou == {"url": "https://upload.wikimedia.org/Empire.jpg", "pagina": "https://pt.wikipedia.org/wiki/Nova_Iorque"}


@pytest.mark.anyio
async def test_sem_foto_na_wikipedia_procura_no_commons():
    commons = [{"index": 1, "title": "File:Praia.jpg", "imageinfo": [{"thumburl": "https://upload.wikimedia.org/praia.jpg", "width": 4000, "height": 2500, "descriptionurl": "https://commons.wikimedia.org/wiki/File:Praia.jpg"}]}]
    cliente, pedidos = _cliente({"pt.wikipedia.org": [_pagina(1, "Uruguai", "Flag_of_Uruguay.svg", 1600, 1066)], "commons.wikimedia.org": commons})
    achou = await BuscadorCapa(cliente).sugerir("Uruguai")
    assert achou["url"] == "https://upload.wikimedia.org/praia.jpg"
    assert [h for h, _ in pedidos] == ["pt.wikipedia.org", "en.wikipedia.org", "commons.wikimedia.org"]


@pytest.mark.anyio
async def test_nada_encontrado_devolve_none():
    cliente, _ = _cliente({})
    assert await BuscadorCapa(cliente).sugerir("Lugar Nenhum") is None


class BuscadorFalso:
    async def sugerir(self, destino):
        return {"url": "https://upload.wikimedia.org/x.jpg", "pagina": "p"} if destino == "Paris" else None


def test_rota_exige_acesso_ao_portal_e_devolve_a_foto():
    chave = ChaveTeste()
    app = criar_app(grafo=object(), conversas=object(), verificador=verificador_de_teste(chave), buscador_capa=BuscadorFalso())
    with TestClient(app) as c:
        assert c.get("/v2/viagens/capa", params={"destino": "Paris"}).status_code == 401
        sem_portal = {"Authorization": f"Bearer {chave.token()}"}
        assert c.get("/v2/viagens/capa", params={"destino": "Paris"}, headers=sem_portal).status_code == 403
        portal = {"Authorization": f"Bearer {chave.token(app_metadata={'apps': ['viagens']})}"}
        r = c.get("/v2/viagens/capa", params={"destino": "Paris"}, headers=portal)
        assert r.status_code == 200 and r.json()["url"].endswith("x.jpg")
        assert c.get("/v2/viagens/capa", params={"destino": "Atlântida"}, headers=portal).status_code == 404
