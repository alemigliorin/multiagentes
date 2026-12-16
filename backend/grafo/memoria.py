"""Memória das conversas (checkpointer do LangGraph) no Postgres do Supabase.

As tabelas ficam no schema `langgraph`, separadas das tabelas do Agno (schema `ai`).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

SCHEMA = "langgraph"


async def _usar_schema(conn: AsyncConnection) -> None:
    await conn.execute(f"SET search_path TO {SCHEMA}")


@asynccontextmanager
async def abrir_memoria(db_url: str) -> AsyncIterator[AsyncPostgresSaver]:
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
        yield memoria
