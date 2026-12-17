"""Banco do backend v2 no Postgres do Supabase: memória das conversas (checkpointer) e registro de conversas.

Tudo fica no schema `langgraph`, separado das tabelas do Agno (schema `ai`), com RLS ligado.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from api_v2.conversas import ConversasPostgres
from dados.documentos import DocumentosPostgres
from dados.midias import MidiasPostgres
from dados.transcricoes import TranscricoesPostgres
from dados.viagens import ViagensPostgres

SCHEMA = "langgraph"


@dataclass
class Banco:
    memoria: AsyncPostgresSaver
    conversas: ConversasPostgres
    transcricoes: TranscricoesPostgres
    documentos: DocumentosPostgres
    midias: MidiasPostgres
    viagens: ViagensPostgres


async def _usar_schema(conn: AsyncConnection) -> None:
    await conn.execute(f"SET search_path TO {SCHEMA}, extensions")  # extensions: onde o Supabase instala o pgvector


@asynccontextmanager
async def abrir_banco(db_url: str) -> AsyncIterator[Banco]:
    async with await AsyncConnection.connect(db_url, autocommit=True) as conn:
        await conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

    pool = AsyncConnectionPool(
        db_url,
        min_size=1,
        max_size=5,
        open=False,
        configure=_usar_schema,
        kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
    )
    async with pool:
        memoria = AsyncPostgresSaver(pool)
        await memoria.setup()
        banco = Banco(memoria=memoria, conversas=ConversasPostgres(pool), transcricoes=TranscricoesPostgres(pool), documentos=DocumentosPostgres(pool), midias=MidiasPostgres(pool), viagens=ViagensPostgres(pool))
        for repositorio in (banco.conversas, banco.transcricoes, banco.documentos, banco.midias):
            await repositorio.preparar()
        await _ligar_rls(pool)
        yield banco


async def _ligar_rls(pool: AsyncConnectionPool) -> None:
    """RLS em todas as tabelas do schema, sem políticas: só o dono (o backend) acessa; a chave pública do navegador não."""
    async with pool.connection() as conn:
        tabelas = await conn.execute("select tablename from pg_tables where schemaname = %s", (SCHEMA,))
        for linha in await tabelas.fetchall():
            await conn.execute(f'alter table "{SCHEMA}"."{linha["tablename"]}" enable row level security')
