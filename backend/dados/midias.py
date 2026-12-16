"""Imagens e vídeos gerados: registro no banco (langgraph.midias) e arquivos no bucket privado `midia` do Supabase Storage.

Os arquivos ficam em `<usuario_id>/...` e as políticas do bucket só deixam cada usuário acessar a própria pasta.
O backend fala com o Storage usando o token do próprio usuário, então não precisa de chave de serviço.
"""

import uuid
from datetime import UTC, datetime

from psycopg_pool import AsyncConnectionPool

BUCKET = "midia"
LIMITE_ARQUIVO = 100 * 1024 * 1024  # repetidos no SQL do bucket abaixo
TIPOS_PERMITIDOS = ["image/png", "image/jpeg", "video/mp4"]

SQL_TABELA = """
create table if not exists midias (
    id uuid primary key,
    usuario_id uuid not null,
    tipo text not null check (tipo in ('imagem', 'video')),
    prompt text not null,
    estado text not null check (estado in ('pronta', 'processando', 'falhou')),
    caminho text,
    operacao text,
    erro text,
    criada_em timestamptz not null default now()
);
create index if not exists midias_usuario_idx on midias (usuario_id, criada_em desc);
"""

SQL_BUCKET = """
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('midia', 'midia', false, 104857600, array['image/png', 'image/jpeg', 'video/mp4'])
on conflict (id) do update set public = false, file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;

do $$ begin
    if not exists (select 1 from pg_policies where schemaname = 'storage' and tablename = 'objects' and policyname = 'midia: cada usuario na propria pasta') then
        create policy "midia: cada usuario na propria pasta" on storage.objects for all to authenticated
            using (bucket_id = 'midia' and (storage.foldername(name))[1] = auth.uid()::text)
            with check (bucket_id = 'midia' and (storage.foldername(name))[1] = auth.uid()::text);
    end if;
end $$;
"""


class MidiasPostgres:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def preparar(self) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(SQL_TABELA)
            await conn.execute(SQL_BUCKET)

    async def criar(self, usuario_id: str, tipo: str, prompt: str, estado: str, caminho: str | None = None, operacao: str | None = None) -> str:
        midia_id = str(uuid.uuid4())
        async with self.pool.connection() as conn:
            await conn.execute(
                "insert into midias (id, usuario_id, tipo, prompt, estado, caminho, operacao) values (%s, %s, %s, %s, %s, %s, %s)",
                (midia_id, usuario_id, tipo, prompt, estado, caminho, operacao),
            )
        return midia_id

    async def obter(self, usuario_id: str, midia_id: str) -> dict | None:
        async with self.pool.connection() as conn:
            cursor = await conn.execute("select id::text as midia_id, tipo, prompt, estado, caminho, operacao, erro, criada_em from midias where usuario_id = %s and id::text = %s", (usuario_id, midia_id))
            return await cursor.fetchone()

    async def concluir(self, usuario_id: str, midia_id: str, caminho: str | None = None, erro: str | None = None) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "update midias set estado = %s, caminho = %s, erro = %s where usuario_id = %s and id::text = %s",
                ("falhou" if erro else "pronta", caminho, erro, usuario_id, midia_id),
            )

    async def listar(self, usuario_id: str, limite: int = 100) -> list[dict]:
        async with self.pool.connection() as conn:
            cursor = await conn.execute("select id::text as midia_id, tipo, prompt, estado, caminho, operacao, erro, criada_em from midias where usuario_id = %s order by criada_em desc limit %s", (usuario_id, limite))
            return await cursor.fetchall()


class MidiasEmMemoria:
    def __init__(self):
        self.itens: dict[str, dict] = {}

    async def criar(self, usuario_id, tipo, prompt, estado, caminho=None, operacao=None) -> str:
        midia_id = str(uuid.uuid4())
        self.itens[midia_id] = {
            "usuario_id": usuario_id,
            "midia_id": midia_id,
            "tipo": tipo,
            "prompt": prompt,
            "estado": estado,
            "caminho": caminho,
            "operacao": operacao,
            "erro": None,
            "criada_em": datetime.now(UTC),
        }
        return midia_id

    async def obter(self, usuario_id, midia_id) -> dict | None:
        item = self.itens.get(midia_id)
        return {k: v for k, v in item.items() if k != "usuario_id"} if item and item["usuario_id"] == usuario_id else None

    async def concluir(self, usuario_id, midia_id, caminho=None, erro=None) -> None:
        if (item := self.itens.get(midia_id)) and item["usuario_id"] == usuario_id:
            item.update(estado="falhou" if erro else "pronta", caminho=caminho, erro=erro)

    async def listar(self, usuario_id, limite=100) -> list[dict]:
        meus = [await self.obter(usuario_id, i) for i, item in self.itens.items() if item["usuario_id"] == usuario_id]
        return sorted(meus, key=lambda m: m["criada_em"], reverse=True)[:limite]
