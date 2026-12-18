"""Leitura das viagens do portal (schema `viagens`) em nome do usuário logado.

O backend se conecta como dono do banco, mas aqui assume o papel `authenticated` com as claims do token
de quem pediu: as políticas de RLS do portal valem como valeriam no navegador.
"""

import json
import re
import unicodedata
from uuid import uuid4

from psycopg.types.json import Jsonb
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
SQL_PROPOSTAS = "select titulo, situacao from viagens.propostas where viagem_id = %s order by criado_em"
SQL_MEMBRO = "select nome from viagens.membros where email = lower(%s)"
SQL_NOVA_PROPOSTA = """
insert into viagens.propostas (viagem_id, origem, tipo, titulo, detalhe, grupo, gravidade, prazo, fonte, confirmado, dados, criado_por)
values (%(viagem_id)s, %(origem)s, %(tipo)s, %(titulo)s, %(detalhe)s, %(grupo)s, %(gravidade)s, %(prazo)s, %(fonte)s, %(confirmado)s, %(dados)s, %(criado_por)s)
returning id, origem, tipo, titulo, detalhe, grupo, gravidade, prazo, fonte, confirmado, dados, situacao
"""
# Confirmação colada: listas com id, para o leitor apontar a reserva, o custo e a tarefa que a confirmação resolve
SQL_CONF_RESERVAS = "select id, tipo, titulo, situacao, data from viagens.reservas where viagem_id = %s order by data nulls last, ordem"
SQL_CONF_CUSTOS = "select id, item from viagens.custos where viagem_id = %s order by ordem"
SQL_CONF_TAREFAS = "select id, grupo, titulo from viagens.tarefas where viagem_id = %s and not feito order by ordem"
# Montagem guiada (3c)
SQL_NOVO_RASCUNHO = "insert into viagens.rascunhos (criado_por) values (%s) returning id, titulo, etapa, esboco, situacao"
SQL_RASCUNHO = "select id, titulo, etapa, esboco, situacao from viagens.rascunhos where id = %s"
SQL_MENSAGENS = "select papel, autor, texto from viagens.mensagens where rascunho_id = %s order by criado_em"
SQL_VIAJANTES = "select nome, papel, nascimento, observacoes from viagens.viajantes order by ordem, nome"
SQL_PASSADAS = "select id, nome, destino, inicio, fim, resumo from viagens.viagens where fim < %s order by inicio desc limit 5"
SQL_CUSTOS_PASSADAS = "select viagem_id, item, minimo, maximo, pago from viagens.custos where viagem_id = any(%s) order by ordem"
SQL_NOVA_MENSAGEM = "insert into viagens.mensagens (rascunho_id, papel, autor, texto, buscas) values (%s, %s, %s, %s, %s)"
SQL_ESBOCO = "update viagens.rascunhos set esboco = %s, atualizado_em = now() where id = %s"
SQL_ATUALIZA_RASCUNHO = "update viagens.rascunhos set titulo = %s, etapa = %s, esboco = %s, atualizado_em = now() where id = %s"
CAMPOS_PROPOSTA = ("tipo", "titulo", "detalhe", "grupo", "gravidade", "prazo", "fonte", "confirmado", "dados")


def chave_titulo(titulo: str) -> str:
    """Título normalizado (sem acento, caixa e pontuação), para reconhecer a mesma proposta escrita de outro jeito."""
    texto = unicodedata.normalize("NFKD", titulo or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def novas_propostas(itens: list[dict], existentes: list[dict]) -> list[dict]:
    """Tira as que repetem uma proposta já registrada (pendente, aceita ou descartada) ou outra do mesmo lote."""
    vistas = {chave_titulo(p["titulo"]) for p in existentes}
    novas = []
    for item in itens:
        chave = chave_titulo(item["titulo"])
        if chave and chave not in vistas:
            vistas.add(chave)
            novas.append(item)
    return novas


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
                "propostas": await (await conn.execute(SQL_PROPOSTAS, (viagem_id,))).fetchall(),
            }

    async def gravar_propostas(self, claims: dict, viagem_id: str, origem: str, itens: list[dict]) -> list[dict]:
        """Grava como pendentes, em nome de quem pediu (RLS vale), só as propostas que ainda não existem na viagem."""
        async with self.pool.connection() as conn, conn.transaction():
            await self._assumir(conn, claims)
            existentes = await (await conn.execute(SQL_PROPOSTAS, (viagem_id,))).fetchall()
            membro = await (await conn.execute(SQL_MEMBRO, (claims.get("email") or "",))).fetchone()
            criado_por = (membro or {}).get("nome") or claims.get("email")
            gravadas = []
            for item in novas_propostas(itens, existentes):
                linha = {c: item.get(c) for c in CAMPOS_PROPOSTA}
                linha.update(tipo=linha["tipo"] or "tarefa", confirmado=linha["confirmado"] is not False, dados=Jsonb(linha["dados"] or {}))
                gravadas.append(await (await conn.execute(SQL_NOVA_PROPOSTA, {**linha, "viagem_id": viagem_id, "origem": origem, "criado_por": criado_por})).fetchone())
            return gravadas

    async def carregar_confirmacao(self, claims: dict, viagem_id: str) -> dict | None:
        """Viagem com reservas, custos e tarefas abertas (com id), para casar uma confirmação colada."""
        async with self.pool.connection() as conn, conn.transaction():
            await self._assumir(conn, claims)
            viagem = await (await conn.execute(SQL_VIAGEM, (viagem_id,))).fetchone()
            if viagem is None:
                return None
            return {
                **viagem,
                "reservas": await (await conn.execute(SQL_CONF_RESERVAS, (viagem_id,))).fetchall(),
                "custos": await (await conn.execute(SQL_CONF_CUSTOS, (viagem_id,))).fetchall(),
                "tarefas": await (await conn.execute(SQL_CONF_TAREFAS, (viagem_id,))).fetchall(),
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

    async def criar_rascunho(self, claims: dict) -> dict:
        async with self.pool.connection() as conn, conn.transaction():
            await self._assumir(conn, claims)
            return await (await conn.execute(SQL_NOVO_RASCUNHO, (await self._autor(conn, claims),))).fetchone()

    async def carregar_conversa(self, claims: dict, rascunho_id: str, hoje) -> dict | None:
        """Rascunho, mensagens, perfil da família e viagens passadas (com custos), ou None se o RLS não deixar."""
        async with self.pool.connection() as conn, conn.transaction():
            await self._assumir(conn, claims)
            rascunho = await (await conn.execute(SQL_RASCUNHO, (rascunho_id,))).fetchone()
            if rascunho is None:
                return None
            passadas = await (await conn.execute(SQL_PASSADAS, (hoje,))).fetchall()
            custos = await (await conn.execute(SQL_CUSTOS_PASSADAS, ([v["id"] for v in passadas],))).fetchall()
            for v in passadas:
                v["custos"] = [c for c in custos if c["viagem_id"] == v["id"]]
            return {
                "rascunho": rascunho,
                "mensagens": await (await conn.execute(SQL_MENSAGENS, (rascunho_id,))).fetchall(),
                "viajantes": await (await conn.execute(SQL_VIAJANTES)).fetchall(),
                "passadas": passadas,
            }

    async def registrar_mensagem(self, claims: dict, rascunho_id: str, texto: str) -> str:
        """Grava a mensagem da família antes de chamar o agente: o outro membro já a vê pelo realtime. Devolve o autor."""
        async with self.pool.connection() as conn, conn.transaction():
            await self._assumir(conn, claims)
            autor = await self._autor(conn, claims)
            await conn.execute(SQL_NOVA_MENSAGEM, (rascunho_id, "familia", autor, texto, Jsonb([])))
            return autor

    async def gravar_resposta(self, claims: dict, rascunho_id: str, resposta: str, etapa: str, esboco: dict, titulo: str, buscas: list[str]):
        async with self.pool.connection() as conn, conn.transaction():
            await self._assumir(conn, claims)
            await conn.execute(SQL_NOVA_MENSAGEM, (rascunho_id, "agente", "Condutor", resposta, Jsonb(buscas)))
            await conn.execute(SQL_ATUALIZA_RASCUNHO, (titulo, etapa, Jsonb(esboco), rascunho_id))

    async def gravar_esboco(self, claims: dict, rascunho_id: str, esboco: dict):
        async with self.pool.connection() as conn, conn.transaction():
            await self._assumir(conn, claims)
            await conn.execute(SQL_ESBOCO, (Jsonb(esboco), rascunho_id))

    @staticmethod
    async def _autor(conn, claims: dict) -> str:
        membro = await (await conn.execute(SQL_MEMBRO, (claims.get("email") or "",))).fetchone()
        return (membro or {}).get("nome") or claims.get("email") or "família"

    @staticmethod
    async def _assumir(conn, claims: dict):
        await conn.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
        await conn.execute("set local role authenticated")

    @classmethod
    async def _roteiro(cls, conn, claims: dict, viagem_id: str) -> dict | None:
        await cls._assumir(conn, claims)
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

    def __init__(self, viagens: dict | None = None, viajantes: list | None = None):
        self.viagens = viagens or {}
        self.viajantes = viajantes or []
        self.rascunhos: dict = {}

    async def carregar(self, claims: dict, viagem_id: str) -> dict | None:
        if "viagens" not in ((claims.get("app_metadata") or {}).get("apps") or []):
            return None
        return self.viagens.get(viagem_id)

    async def gravar_propostas(self, claims: dict, viagem_id: str, origem: str, itens: list[dict]) -> list[dict]:
        viagem = await self.carregar(claims, viagem_id)
        if viagem is None:
            raise LookupError(viagem_id)
        existentes = viagem.setdefault("propostas", [])
        gravadas = []
        for item in novas_propostas(itens, existentes):
            nova = {**{c: item.get(c) for c in CAMPOS_PROPOSTA}, "id": f"p{len(existentes) + 1}", "origem": origem, "situacao": "pendente"}
            nova["tipo"] = nova["tipo"] or "tarefa"
            nova["dados"] = nova["dados"] or {}
            existentes.append(nova)
            gravadas.append(nova)
        return gravadas

    async def carregar_confirmacao(self, claims: dict, viagem_id: str) -> dict | None:
        viagem = await self.carregar(claims, viagem_id)
        if viagem is None:
            return None
        return {**viagem, "tarefas": [t for t in viagem.get("tarefas") or [] if not t.get("feito")]}

    # Montagem guiada (3c), com o mesmo critério de acesso do RLS (permissão `viagens`)
    def _pode(self, claims: dict) -> bool:
        return "viagens" in ((claims.get("app_metadata") or {}).get("apps") or [])

    async def criar_rascunho(self, claims: dict) -> dict:
        if not self._pode(claims):
            raise PermissionError("sem acesso")
        rascunho = {"id": str(uuid4()), "titulo": "Viagem nova", "etapa": "entender", "esboco": {}, "situacao": "aberto", "mensagens": []}
        self.rascunhos[rascunho["id"]] = rascunho
        return {k: v for k, v in rascunho.items() if k != "mensagens"}

    async def carregar_conversa(self, claims: dict, rascunho_id: str, hoje) -> dict | None:
        rascunho = self.rascunhos.get(rascunho_id) if self._pode(claims) else None
        if rascunho is None:
            return None
        passadas = [{"id": i, **v} for i, v in self.viagens.items() if v.get("fim") and v["fim"] < hoje]
        return {
            "rascunho": {k: v for k, v in rascunho.items() if k != "mensagens"},
            "mensagens": list(rascunho["mensagens"]),
            "viajantes": list(self.viajantes),
            "passadas": passadas,
        }

    async def registrar_mensagem(self, claims: dict, rascunho_id: str, texto: str) -> str:
        autor = claims.get("email") or "família"
        self.rascunhos[rascunho_id]["mensagens"].append({"papel": "familia", "autor": autor, "texto": texto})
        return autor

    async def gravar_resposta(self, claims: dict, rascunho_id: str, resposta: str, etapa: str, esboco: dict, titulo: str, buscas: list[str]):
        r = self.rascunhos[rascunho_id]
        r["mensagens"].append({"papel": "agente", "autor": "Condutor", "texto": resposta, "buscas": buscas})
        r.update(titulo=titulo, etapa=etapa, esboco=esboco)

    async def gravar_esboco(self, claims: dict, rascunho_id: str, esboco: dict):
        self.rascunhos[rascunho_id]["esboco"] = esboco

    async def carregar_roteiro(self, claims: dict, viagem_id: str) -> dict | None:
        apps = (claims.get("app_metadata") or {}).get("apps") or []
        if not any(a in apps for a in APPS_ROTEIRO):
            return None
        viagem = self.viagens.get(viagem_id)
        return None if viagem is None else {k: v for k, v in viagem.items() if k not in ("tarefas", "custos", "propostas")}
