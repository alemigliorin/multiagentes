"""Leitura das viagens do portal (schema `viagens`) em nome do usuário logado.

O backend se conecta como dono do banco, mas aqui assume o papel `authenticated` com as claims do token
de quem pediu: as políticas de RLS do portal valem como valeriam no navegador.
"""

import json

from psycopg_pool import AsyncConnectionPool

SQL_VIAGEM = "select nome, destino, inicio, fim, resumo from viagens.viagens where id = %s"
SQL_DIAS = "select id, data, titulo, local, dica from viagens.dias where viagem_id = %s order by data"
SQL_ATIVIDADES = "select dia_id, hora, texto, destaque from viagens.atividades where viagem_id = %s order by ordem, hora"
# Sem código de reserva e contato: o modelo não precisa deles para analisar a viagem
SQL_RESERVAS = "select tipo, titulo, situacao, data, hora, nota from viagens.reservas where viagem_id = %s order by data nulls last, ordem"
SQL_TAREFAS = "select grupo, titulo, prazo, nota, feito from viagens.tarefas where viagem_id = %s order by ordem"
SQL_CUSTOS = "select item, minimo, maximo, pago, estimado from viagens.custos where viagem_id = %s order by ordem"
# O roteiro em PDF leva código e contato, que se usam sem internet; link não, porque no PDF impresso não abre
SQL_RESERVAS_ROTEIRO = "select tipo, titulo, situacao, data, hora, codigo, contato, nota from viagens.reservas where viagem_id = %s order by data nulls last, hora nulls last, ordem"
APPS_ROTEIRO = ("viagens", "viagens-leitura")


class ViagensPostgres:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def carregar(self, claims: dict, viagem_id: str) -> dict | None:
        """A viagem completa, ou None se não existir ou se o RLS não deixar o usuário vê-la."""
        async with self.pool.connection() as conn, conn.transaction():
            base = await self._roteiro(conn, claims, viagem_id)
            if base is None:
                return None
            return {
                **base,
                "reservas": await (await conn.execute(SQL_RESERVAS, (viagem_id,))).fetchall(),
                "tarefas": await (await conn.execute(SQL_TAREFAS, (viagem_id,))).fetchall(),
                "custos": await (await conn.execute(SQL_CUSTOS, (viagem_id,))).fetchall(),
            }

    async def carregar_roteiro(self, claims: dict, viagem_id: str) -> dict | None:
        """Só o que vai no roteiro em PDF: viagem, dias, atividades e reservas com código e contato.

        Não lê tarefas nem custos, que a conta só de leitura (Hermes) não alcança.
        """
        async with self.pool.connection() as conn, conn.transaction():
            base = await self._roteiro(conn, claims, viagem_id)
            if base is None:
                return None
            return {**base, "reservas": await (await conn.execute(SQL_RESERVAS_ROTEIRO, (viagem_id,))).fetchall()}

    @staticmethod
    async def _roteiro(conn, claims: dict, viagem_id: str) -> dict | None:
        await conn.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
        await conn.execute("set local role authenticated")
        viagem = await (await conn.execute(SQL_VIAGEM, (viagem_id,))).fetchone()
        if viagem is None:
            return None
        dias = await (await conn.execute(SQL_DIAS, (viagem_id,))).fetchall()
        atividades = await (await conn.execute(SQL_ATIVIDADES, (viagem_id,))).fetchall()
        por_dia: dict = {}
        for a in atividades:
            por_dia.setdefault(a.pop("dia_id"), []).append(a)
        return {**viagem, "dias": [{**{k: v for k, v in d.items() if k != "id"}, "atividades": por_dia.get(d["id"], [])} for d in dias]}


class ViagensEmMemoria:
    """Para testes: guarda viagens por id e só as entrega a quem tem a permissão `viagens`, como o RLS."""

    def __init__(self, viagens: dict | None = None):
        self.viagens = viagens or {}

    async def carregar(self, claims: dict, viagem_id: str) -> dict | None:
        if "viagens" not in ((claims.get("app_metadata") or {}).get("apps") or []):
            return None
        return self.viagens.get(viagem_id)

    async def carregar_roteiro(self, claims: dict, viagem_id: str) -> dict | None:
        apps = (claims.get("app_metadata") or {}).get("apps") or []
        if not any(a in apps for a in APPS_ROTEIRO):
            return None
        viagem = self.viagens.get(viagem_id)
        return None if viagem is None else {k: v for k, v in viagem.items() if k not in ("tarefas", "custos")}
