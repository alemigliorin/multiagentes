"""Registro das conversas de cada usuário (dono, título e datas), na tabela langgraph.conversas."""

from datetime import UTC, datetime

from psycopg_pool import AsyncConnectionPool

LIMITE_LISTA = 200
TAMANHO_TITULO = 80

SQL_TABELA = """
create table if not exists conversas (
    usuario_id uuid not null,
    conversa_id text not null,
    titulo text not null,
    criada_em timestamptz not null default now(),
    atualizada_em timestamptz not null default now(),
    primary key (usuario_id, conversa_id)
)
"""


def titulo_de(mensagem: str) -> str:
    linha = " ".join(mensagem.split())
    return linha if len(linha) <= TAMANHO_TITULO else linha[: TAMANHO_TITULO - 1] + "…"


class ConversasPostgres:
    def __init__(self, pool: AsyncConnectionPool, schema: str):
        self.pool = pool
        self.schema = schema

    async def preparar(self) -> None:
        """Cria a tabela e liga o RLS em todas as tabelas do schema (sem políticas: só o dono acessa)."""
        async with self.pool.connection() as conn:
            await conn.execute(SQL_TABELA)
            tabelas = await conn.execute("select tablename from pg_tables where schemaname = %s", (self.schema,))
            for linha in await tabelas.fetchall():
                await conn.execute(f'alter table "{self.schema}"."{linha["tablename"]}" enable row level security')

    async def registrar(self, usuario_id: str, conversa_id: str, primeira_mensagem: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                """insert into conversas (usuario_id, conversa_id, titulo) values (%s, %s, %s)
                   on conflict (usuario_id, conversa_id) do update set atualizada_em = now()""",
                (usuario_id, conversa_id, titulo_de(primeira_mensagem)),
            )

    async def listar(self, usuario_id: str) -> list[dict]:
        async with self.pool.connection() as conn:
            cursor = await conn.execute(
                "select conversa_id, titulo, criada_em, atualizada_em from conversas where usuario_id = %s order by atualizada_em desc limit %s",
                (usuario_id, LIMITE_LISTA),
            )
            return await cursor.fetchall()

    async def existe(self, usuario_id: str, conversa_id: str) -> bool:
        async with self.pool.connection() as conn:
            cursor = await conn.execute("select 1 from conversas where usuario_id = %s and conversa_id = %s", (usuario_id, conversa_id))
            return await cursor.fetchone() is not None

    async def apagar(self, usuario_id: str, conversa_id: str) -> bool:
        async with self.pool.connection() as conn:
            cursor = await conn.execute("delete from conversas where usuario_id = %s and conversa_id = %s returning 1", (usuario_id, conversa_id))
            return await cursor.fetchone() is not None


class ConversasEmMemoria:
    """Mesma interface, em RAM. Usada nos testes."""

    def __init__(self):
        self._dados: dict[tuple[str, str], dict] = {}

    async def registrar(self, usuario_id: str, conversa_id: str, primeira_mensagem: str) -> None:
        agora = datetime.now(UTC)
        atual = self._dados.get((usuario_id, conversa_id))
        if atual:
            atual["atualizada_em"] = agora
        else:
            self._dados[(usuario_id, conversa_id)] = {"conversa_id": conversa_id, "titulo": titulo_de(primeira_mensagem), "criada_em": agora, "atualizada_em": agora}

    async def listar(self, usuario_id: str) -> list[dict]:
        minhas = [dict(c) for (dono, _), c in self._dados.items() if dono == usuario_id]
        return sorted(minhas, key=lambda c: c["atualizada_em"], reverse=True)[:LIMITE_LISTA]

    async def existe(self, usuario_id: str, conversa_id: str) -> bool:
        return (usuario_id, conversa_id) in self._dados

    async def apagar(self, usuario_id: str, conversa_id: str) -> bool:
        return self._dados.pop((usuario_id, conversa_id), None) is not None
