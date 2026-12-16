"""Documentos (PDFs) indexados para busca por significado: tabela de documentos e de trechos com pgvector."""

import math
import uuid
from datetime import UTC, datetime

from psycopg_pool import AsyncConnectionPool

DIMENSAO = 1536  # text-embedding-3-small

SQL_TABELAS = [
    """create table if not exists documentos (
        id uuid primary key,
        usuario_id uuid not null,
        nome text not null,
        paginas int not null,
        criado_em timestamptz not null default now()
    )""",
    f"""create table if not exists trechos (
        id bigserial primary key,
        documento_id uuid not null references documentos(id) on delete cascade,
        usuario_id uuid not null,
        pagina int not null,
        conteudo text not null,
        embedding vector({DIMENSAO}) not null
    )""",
    "create index if not exists trechos_usuario_idx on trechos (usuario_id)",
    "create index if not exists trechos_embedding_idx on trechos using hnsw (embedding vector_cosine_ops)",
]


def _vetor(valores: list[float]) -> str:
    return "[" + ",".join(f"{v:.7f}" for v in valores) + "]"


class DocumentosPostgres:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def preparar(self) -> None:
        async with self.pool.connection() as conn:
            for sql in SQL_TABELAS:
                await conn.execute(sql)

    async def adicionar(self, usuario_id: str, nome: str, paginas: int, trechos: list[tuple[int, str, list[float]]], documento_id: str | None = None) -> str:
        documento_id = documento_id or str(uuid.uuid4())
        async with self.pool.connection() as conn, conn.transaction():
            await conn.execute("insert into documentos (id, usuario_id, nome, paginas) values (%s, %s, %s, %s)", (documento_id, usuario_id, nome, paginas))
            async with conn.cursor() as cur:
                await cur.executemany(
                    "insert into trechos (documento_id, usuario_id, pagina, conteudo, embedding) values (%s, %s, %s, %s, %s::vector)",
                    [(documento_id, usuario_id, pagina, conteudo, _vetor(emb)) for pagina, conteudo, emb in trechos],
                )
        return documento_id

    async def listar(self, usuario_id: str) -> list[dict]:
        async with self.pool.connection() as conn:
            cursor = await conn.execute(
                """select d.id::text as documento_id, d.nome, d.paginas, count(t.id) as trechos, d.criado_em
                   from documentos d left join trechos t on t.documento_id = d.id
                   where d.usuario_id = %s group by d.id order by d.criado_em desc""",
                (usuario_id,),
            )
            return await cursor.fetchall()

    async def apagar(self, usuario_id: str, documento_id: str) -> bool:
        async with self.pool.connection() as conn:
            cursor = await conn.execute("delete from documentos where usuario_id = %s and id::text = %s returning 1", (usuario_id, documento_id))
            return await cursor.fetchone() is not None

    async def buscar(self, usuario_id: str, embedding: list[float], limite: int = 6) -> list[dict]:
        async with self.pool.connection() as conn:
            cursor = await conn.execute(
                """select d.nome, t.pagina, t.conteudo, 1 - (t.embedding <=> %s::vector) as similaridade
                   from trechos t join documentos d on d.id = t.documento_id
                   where t.usuario_id = %s order by t.embedding <=> %s::vector limit %s""",
                (_vetor(embedding), usuario_id, _vetor(embedding), limite),
            )
            return await cursor.fetchall()


def _cosseno(a: list[float], b: list[float]) -> float:
    produto = sum(x * y for x, y in zip(a, b, strict=True))
    return produto / ((math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))) or 1)


class DocumentosEmMemoria:
    def __init__(self):
        self.documentos: dict[str, dict] = {}
        self.trechos: list[dict] = []

    async def adicionar(self, usuario_id, nome, paginas, trechos, documento_id=None) -> str:
        documento_id = documento_id or str(uuid.uuid4())
        self.documentos[documento_id] = {"usuario_id": usuario_id, "nome": nome, "paginas": paginas, "criado_em": datetime.now(UTC)}
        self.trechos += [{"documento_id": documento_id, "usuario_id": usuario_id, "pagina": p, "conteudo": c, "embedding": e} for p, c, e in trechos]
        return documento_id

    async def listar(self, usuario_id) -> list[dict]:
        return [{"documento_id": i, "nome": d["nome"], "paginas": d["paginas"], "trechos": sum(t["documento_id"] == i for t in self.trechos), "criado_em": d["criado_em"]} for i, d in self.documentos.items() if d["usuario_id"] == usuario_id]

    async def apagar(self, usuario_id, documento_id) -> bool:
        if self.documentos.get(documento_id, {}).get("usuario_id") != usuario_id:
            return False
        del self.documentos[documento_id]
        self.trechos = [t for t in self.trechos if t["documento_id"] != documento_id]
        return True

    async def buscar(self, usuario_id, embedding, limite=6) -> list[dict]:
        meus = [t for t in self.trechos if t["usuario_id"] == usuario_id]
        ordenados = sorted(meus, key=lambda t: _cosseno(t["embedding"], embedding), reverse=True)[:limite]
        return [{"nome": self.documentos[t["documento_id"]]["nome"], "pagina": t["pagina"], "conteudo": t["conteudo"], "similaridade": _cosseno(t["embedding"], embedding)} for t in ordenados]
