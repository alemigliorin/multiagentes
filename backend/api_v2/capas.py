"""Capa sugerida para uma viagem: a foto de abertura do artigo da Wikipédia sobre o destino.

O portal não fala com a Wikipédia (a política de segurança do site só libera o Supabase e esta API), então a busca
fica aqui. Devolve o endereço de uma miniatura de 1600 px em upload.wikimedia.org, que o portal grava como capa.
Bandeira, brasão, logotipo (SVG ou PNG), imagem pequena ou em pé não servem de capa: aí tenta o próximo resultado,
depois a Wikipédia em inglês e, por fim, uma busca de fotos no Wikimedia Commons.
"""

import re

import httpx

CABECALHO = {"User-Agent": "viagens-portal/1.0 (family travel portal; read-only)"}  # só ASCII em cabeçalho HTTP
LARGURA = 1600
MIN_LARGURA = 800


def consultas(destino: str) -> list[str]:
    """'Rio de Janeiro (Copacabana, Leme)' → ['Rio de Janeiro']; 'Gramado e Canela' → ['Gramado e Canela', 'Gramado']."""
    limpo = re.sub(r"\([^)]*\)", " ", destino or "")
    limpo = re.sub(r"\s+", " ", limpo).strip(" ,;-")
    if not limpo:
        return []
    primeiro = re.split(r",|;| e | com | - ", limpo)[0].strip()
    return list(dict.fromkeys(c for c in (limpo, primeiro) if c))


def serve_de_capa(nome: str | None, largura: int | None, altura: int | None) -> bool:
    if not nome or not largura or not altura:
        return False
    if re.search(r"\.(svg|png|gif|tiff?)$", nome, re.I) or re.search(r"flag|bandeira|bras[ãa]o|coat_of_arms|logo|mapa|map_|locator", nome, re.I):
        return False
    return largura >= MIN_LARGURA and largura >= altura * 1.2


class BuscadorCapa:
    def __init__(self, cliente: httpx.AsyncClient | None = None):
        self._cliente = cliente

    async def _get(self, url: str, params: dict) -> dict:
        if self._cliente:
            r = await self._cliente.get(url, params=params, headers=CABECALHO, timeout=10)
        else:
            async with httpx.AsyncClient() as c:
                r = await c.get(url, params=params, headers=CABECALHO, timeout=10)
        r.raise_for_status()
        return r.json()

    async def _wikipedia(self, lingua: str, consulta: str) -> dict | None:
        dados = await self._get(
            f"https://{lingua}.wikipedia.org/w/api.php",
            {
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrsearch": consulta,
                "gsrlimit": 3,
                "prop": "pageimages",
                "piprop": "thumbnail|name",
                "pithumbsize": LARGURA,
                "pilicense": "any",
            },
        )
        paginas = sorted((dados.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for p in paginas:
            t = p.get("thumbnail") or {}
            if serve_de_capa(p.get("pageimage"), t.get("width"), t.get("height")):
                return {"url": t["source"], "pagina": f"https://{lingua}.wikipedia.org/wiki/{p['title'].replace(' ', '_')}"}
        return None

    async def _commons(self, consulta: str) -> dict | None:
        dados = await self._get(
            "https://commons.wikimedia.org/w/api.php",
            {
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrnamespace": 6,
                "gsrlimit": 10,
                "gsrsearch": f"{consulta} filetype:bitmap",
                "prop": "imageinfo",
                "iiprop": "url|size",
                "iiurlwidth": LARGURA,
            },
        )
        paginas = sorted((dados.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for p in paginas:
            i = (p.get("imageinfo") or [{}])[0]
            if serve_de_capa(p.get("title"), i.get("width"), i.get("height")) and i.get("thumburl"):
                return {"url": i["thumburl"], "pagina": i.get("descriptionurl", "")}
        return None

    async def sugerir(self, destino: str) -> dict | None:
        for consulta in consultas(destino):
            for buscar, args in ((self._wikipedia, ("pt", consulta)), (self._wikipedia, ("en", consulta)), (self._commons, (consulta,))):
                try:
                    achou = await buscar(*args)
                except (httpx.HTTPError, ValueError):
                    continue
                if achou:
                    return achou
        return None
