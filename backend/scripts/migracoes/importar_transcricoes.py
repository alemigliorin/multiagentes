"""Importa o transcricoes.json antigo para a tabela langgraph.transcricoes, como dados de um usuário.

A partir de backend/:
    uv run python -m scripts.migracoes.importar_transcricoes --email voce@exemplo.com [--arquivo transcricoes.json]

Pode ser rodado mais de uma vez: o mesmo vídeo do mesmo criador é atualizado, não duplicado.
"""

import argparse
import asyncio
import json
from pathlib import Path

from psycopg import AsyncConnection

from config.settings import settings
from grafo.memoria import abrir_banco


def ler_arquivo(caminho: Path) -> list[tuple[str, str, str]]:
    """Devolve (criador, vídeo, texto) de cada transcrição não vazia do arquivo."""
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    return [(criador, item.get("arquivo", ""), item["transcricao"].strip()) for criador, itens in dados.items() for item in itens if item.get("transcricao", "").strip()]


async def id_do_usuario(email: str) -> str:
    async with await AsyncConnection.connect(settings.SUPABASE_DB_URL) as conn:
        cursor = await conn.execute("select id from auth.users where lower(email) = lower(%s)", (email,))
        linha = await cursor.fetchone()
    if not linha:
        raise SystemExit(f"Usuário {email} não encontrado no Supabase Auth.")
    return str(linha[0])


async def main(email: str, arquivo: Path) -> None:
    transcricoes = ler_arquivo(arquivo)
    usuario_id = await id_do_usuario(email)
    async with abrir_banco(settings.SUPABASE_DB_URL) as banco:
        for criador, video, texto in transcricoes:
            await banco.transcricoes.adicionar(usuario_id, criador, video, texto)
        print(f"{len(transcricoes)} transcrições importadas. Criadores: {await banco.transcricoes.criadores(usuario_id)}")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--email", required=True)
    args.add_argument("--arquivo", type=Path, default=Path("transcricoes.json"))
    opcoes = args.parse_args()
    asyncio.run(main(opcoes.email, opcoes.arquivo))
