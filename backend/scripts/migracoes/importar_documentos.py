"""Copia os PDFs indexados pelo Agno (ai.pdf_documents) para langgraph.documentos/trechos, como dados de um usuário.

Reaproveita os embeddings (mesmo modelo, text-embedding-3-small) e descarta cópias repetidas do mesmo documento.
A partir de backend/:
    uv run python -m scripts.migracoes.importar_documentos --email voce@exemplo.com
"""

import argparse
import asyncio
import hashlib
import re

from psycopg import AsyncConnection
from psycopg.rows import dict_row

from config.settings import settings
from grafo.memoria import abrir_banco
from scripts.migracoes.importar_transcricoes import id_do_usuario

NOME_GERADO = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.pdf$")


def escolher_documentos(trechos: list[dict]) -> dict[str, list[dict]]:
    """Agrupa os trechos por documento e mantém uma cópia de cada conteúdo, preferindo nomes legíveis aos gerados (uuid)."""
    por_nome: dict[str, list[dict]] = {}
    for t in trechos:
        por_nome.setdefault(t["name"], []).append(t)
    escolhidos: dict[str, tuple[str, list[dict]]] = {}
    for nome, itens in sorted(por_nome.items(), key=lambda par: bool(NOME_GERADO.match(par[0]))):
        assinatura = hashlib.md5("".join(sorted(i["content"] for i in itens)).encode(), usedforsecurity=False).hexdigest()
        escolhidos.setdefault(assinatura, (nome, itens))
    return dict(escolhidos.values())


async def main(email: str) -> None:
    usuario_id = await id_do_usuario(email)
    async with await AsyncConnection.connect(settings.SUPABASE_DB_URL, row_factory=dict_row) as conn:
        cursor = await conn.execute("select name, content, embedding::text as embedding, coalesce((meta_data->>'page')::int, 0) as pagina from ai.pdf_documents")
        trechos = await cursor.fetchall()
    documentos = escolher_documentos(trechos)
    async with abrir_banco(settings.SUPABASE_DB_URL) as banco:
        existentes = {d["nome"] for d in await banco.documentos.listar(usuario_id)}
        for nome, itens in documentos.items():
            if nome in existentes:
                print(f"Já existe, mantido: {nome}")
                continue
            itens.sort(key=lambda i: i["pagina"])
            vetores = [[float(x) for x in i["embedding"].strip("[]").split(",")] for i in itens]
            paginas = max(i["pagina"] for i in itens) or 1
            await banco.documentos.adicionar(usuario_id, nome, paginas, [(i["pagina"], i["content"], v) for i, v in zip(itens, vetores, strict=True)])
            print(f"Importado: {nome} ({len(itens)} trechos)")
        print(f"{len(trechos)} trechos lidos, {len(documentos)} documentos distintos.")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--email", required=True)
    asyncio.run(main(args.parse_args().email))
