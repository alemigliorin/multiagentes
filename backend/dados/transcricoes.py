"""Transcrições de Reels de criadores de conteúdo, usadas pelo Copywriter para modelar estilo."""

from psycopg_pool import AsyncConnectionPool

SQL_TABELA = """
create table if not exists transcricoes (
    id bigserial primary key,
    usuario_id uuid not null,
    criador text not null,
    video text not null,
    texto text not null,
    criada_em timestamptz not null default now(),
    unique (usuario_id, criador, video)
)
"""


def normalizar_criador(nome: str) -> str:
    return "".join(c for c in nome.strip().lower().replace(" ", "_") if c.isalnum() or c in "_-")


class TranscricoesPostgres:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def preparar(self) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(SQL_TABELA)

    async def adicionar(self, usuario_id: str, criador: str, video: str, texto: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                """insert into transcricoes (usuario_id, criador, video, texto) values (%s, %s, %s, %s)
                   on conflict (usuario_id, criador, video) do update set texto = excluded.texto""",
                (usuario_id, normalizar_criador(criador), video, texto),
            )

    async def criadores(self, usuario_id: str) -> dict[str, int]:
        async with self.pool.connection() as conn:
            cursor = await conn.execute("select criador, count(*) as total from transcricoes where usuario_id = %s group by criador order by criador", (usuario_id,))
            return {linha["criador"]: linha["total"] for linha in await cursor.fetchall()}

    async def do_criador(self, usuario_id: str, criador: str) -> list[str]:
        async with self.pool.connection() as conn:
            cursor = await conn.execute("select texto from transcricoes where usuario_id = %s and criador = %s order by id", (usuario_id, normalizar_criador(criador)))
            return [linha["texto"] for linha in await cursor.fetchall()]


class TranscricoesEmMemoria:
    def __init__(self):
        self._dados: dict[tuple[str, str, str], str] = {}

    async def adicionar(self, usuario_id: str, criador: str, video: str, texto: str) -> None:
        self._dados[(usuario_id, normalizar_criador(criador), video)] = texto

    async def criadores(self, usuario_id: str) -> dict[str, int]:
        contagem: dict[str, int] = {}
        for dono, criador, _ in self._dados:
            if dono == usuario_id:
                contagem[criador] = contagem.get(criador, 0) + 1
        return dict(sorted(contagem.items()))

    async def do_criador(self, usuario_id: str, criador: str) -> list[str]:
        alvo = normalizar_criador(criador)
        return [texto for (dono, c, _), texto in self._dados.items() if dono == usuario_id and c == alvo]
