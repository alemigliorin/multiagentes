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

SCHEMA = "langgraph"


@dataclass
class Banco:
    memoria: AsyncPostgresSaver
    conversas: ConversasPostgres


async def _usar_schema(conn: AsyncConnection) -> None:
    await conn.execute(f"SET search_path TO {SCHEMA}")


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
        conversas = ConversasPostgres(pool, SCHEMA)
        await conversas.preparar()
        yield Banco(memoria=memoria, conversas=conversas)
