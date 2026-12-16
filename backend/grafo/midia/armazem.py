"""Envio e links assinados no Supabase Storage, sempre com o token do usuário (as políticas do bucket valem para ele)."""

from urllib.parse import quote

import httpx

from dados.midias import BUCKET

VALIDADE_LINK = 7 * 24 * 3600


class ErroArmazem(RuntimeError):
    pass


class ArmazemSupabase:
    def __init__(self, supabase_url: str, chave_publica: str, cliente: httpx.AsyncClient | None = None):
        self.base = f"{supabase_url.rstrip('/')}/storage/v1"
        self.chave = chave_publica
        self.cliente = cliente or httpx.AsyncClient(timeout=120)

    def _cabecalhos(self, token: str) -> dict:
        return {"apikey": self.chave, "Authorization": f"Bearer {token}"}

    async def enviar(self, token: str, caminho: str, conteudo: bytes, tipo: str) -> None:
        resposta = await self.cliente.post(f"{self.base}/object/{BUCKET}/{quote(caminho)}", content=conteudo, headers={**self._cabecalhos(token), "Content-Type": tipo})
        if resposta.status_code >= 300:
            raise ErroArmazem(f"Storage recusou o envio ({resposta.status_code}): {resposta.text[:200]}")

    async def links(self, token: str, caminhos: list[str], validade: int = VALIDADE_LINK) -> dict[str, str]:
        if not caminhos:
            return {}
        resposta = await self.cliente.post(f"{self.base}/object/sign/{BUCKET}", json={"expiresIn": validade, "paths": caminhos}, headers=self._cabecalhos(token))
        if resposta.status_code >= 300:
            raise ErroArmazem(f"Storage recusou os links ({resposta.status_code}): {resposta.text[:200]}")
        return {item["path"]: f"{self.base}{item['signedURL']}" for item in resposta.json() if item.get("signedURL")}


class ArmazemEmMemoria:
    """Para testes. As políticas por pasta são do Supabase; aqui só se exige que haja um token."""

    def __init__(self):
        self.arquivos: dict[str, tuple[bytes, str]] = {}

    async def enviar(self, token, caminho, conteudo, tipo) -> None:
        if not token:
            raise ErroArmazem("Sem token.")
        self.arquivos[caminho] = (conteudo, tipo)

    async def links(self, token, caminhos, validade=VALIDADE_LINK) -> dict[str, str]:
        return {c: f"https://armazem.teste/{c}?token=assinado" for c in caminhos if c in self.arquivos}
