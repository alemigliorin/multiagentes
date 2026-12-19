"""Condutor de Viagens (3c): conversa com a família para montar uma viagem nova e consolida um esboço estruturado.

A conversa fica no banco (viagens.mensagens); a cada mensagem o agente recebe o perfil da família, as viagens
passadas, o esboço atual e as últimas mensagens, e devolve a resposta, a etapa e o esboço inteiro atualizado.
"""

import json
import re
from datetime import date
from typing import Literal

from langchain.agents import create_agent
from langchain.agents.middleware import ToolCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, Field

from config.settings import settings
from grafo.ferramentas.busca import busca_rapida
from grafo.modelos import obter_modelo
from grafo.prompts import ler_prompt

MAX_BUSCAS = 3
HISTORICO = 30  # últimas mensagens que vão no pedido; o esboço guarda o que importa das anteriores
LIMITE_MENSAGEM = 4000
Etapa = Literal["entender", "destino", "esqueleto", "detalhes"]


class Pessoa(BaseModel):
    nome: str
    idade: int | None = Field(default=None, description="Idade na data da viagem")
    observacao: str | None = None


class Opcao(BaseModel):
    destino: str
    porque: str = Field(description="Por que combina com esta família, em uma frase")
    pros: list[str] = Field(default_factory=list)
    contras: list[str] = Field(default_factory=list)
    fonte: str | None = None


class Base(BaseModel):
    local: str
    noites: int | None = None
    porque: str | None = None


class Bloco(BaseModel):
    bloco: str = Field(description="transporte até o destino, hospedagem, deslocamento local, passeios, alimentação, compras pessoais")
    minimo: float | None = None
    maximo: float | None = None
    nota: str | None = None


class Atencao(BaseModel):
    tipo: Literal["documento", "reserva", "outro"] = Field(default="outro", description="documento: requisito legal (RG, passaporte, autorização, vacina)")
    titulo: str = Field(description="O que pode travar ou encarecer a viagem (documento, autorização, reservar cedo)")
    detalhe: str | None = None
    fonte: str | None = Field(default=None, description="Link oficial que sustenta o item")
    confirmado: bool = Field(default=False, description="true só se confirmado no órgão emissor")


class Esboco(BaseModel):
    titulo: str | None = Field(default=None, description="Nome curto da viagem, como 'Chile 2027'")
    quem_vai: list[Pessoa] = Field(default_factory=list)
    saida_de: str | None = None
    inicio: date | None = Field(default=None, description="Só com data exata dada pela família; senão fica vazio e o período vai em `periodo`")
    fim: date | None = Field(default=None, description="Só com data exata dada pela família")
    periodo: str | None = Field(default=None, description="Quando, se ainda não há datas exatas ('julho de 2027, 7 a 9 noites')")
    orcamento: str | None = None
    preferencias: list[str] = Field(default_factory=list)
    evitar: list[str] = Field(default_factory=list)
    opcoes: list[Opcao] = Field(default_factory=list, description="Destinos em consideração")
    destino: str | None = Field(default=None, description="Destino escolhido pela família")
    bases: list[Base] = Field(default_factory=list)
    transporte: str | None = None
    custos: list[Bloco] = Field(default_factory=list)
    atencao: list[Atencao] = Field(default_factory=list)
    em_aberto: list[str] = Field(default_factory=list, description="Decisões que faltam")


class RespostaCondutor(BaseModel):
    resposta: str
    etapa: Etapa
    esboco: Esboco


def criar_condutor(modelo: BaseChatModel | None = None, ferramentas: list | None = None):
    return create_agent(
        modelo or obter_modelo(settings.VIAGENS_MODEL_ID),
        tools=ferramentas if ferramentas is not None else [busca_rapida],
        system_prompt=ler_prompt("condutor_viagem"),
        response_format=ToolStrategy(RespostaCondutor),
        middleware=[ToolCallLimitMiddleware(tool_name="busca_rapida", run_limit=MAX_BUSCAS)],
        name="condutor_viagem",
    )


def idade(nascimento: date | None, em: date) -> int | None:
    if nascimento is None:
        return None
    return em.year - nascimento.year - ((em.month, em.day) < (nascimento.month, nascimento.day))


def _data(valor) -> date | None:
    if isinstance(valor, date) or valor is None:
        return valor
    try:
        return date.fromisoformat(str(valor))
    except ValueError:
        return None


# A família pediu que cada pessoa seja tratada só pelo nome: o vínculo (enteada, pai biológico) sai das observações
# antes de chegar aos agentes, para não ser repetido nas respostas, no esboço e nas tarefas.
_VINCULOS = [
    (re.compile(r"\b(f?ilh[ao]s?\s+)?entead[ao]s?\b\s*", re.I), ""),
    (re.compile(r"\b(padrasto|madrasta)\b\s*", re.I), ""),
    (re.compile(r"\b(pai|m[ãa]e)\s+biol[óo]gic[oa]\b", re.I), lambda m: m.group(1)),
]


def sem_vinculo(texto: str) -> str:
    for padrao, troca in _VINCULOS:
        texto = padrao.sub(troca, texto)
    texto = re.sub(r"\s{2,}", " ", texto).strip()
    return texto[:1].upper() + texto[1:]


def perfil_da_familia(viajantes: list[dict], esboco: dict, hoje: date) -> str:
    """Uma linha por pessoa, com a idade calculada na data da viagem (ou hoje, se ainda não há data)."""
    referencia = _data(esboco.get("inicio")) or hoje
    linhas = []
    for v in viajantes:
        partes = [v["nome"]]
        papel = {"enteada": "filha", "enteado": "filho"}.get((v.get("papel") or "").strip().lower(), v.get("papel") or "")
        if papel := sem_vinculo(papel).lower():
            partes.append(papel)
        anos = idade(_data(v.get("nascimento")), referencia)
        if anos is not None:
            partes.append("menos de 1 ano" if anos < 1 else f"{anos} anos")
        linha = " · ".join(partes)
        if v.get("observacoes"):
            linha += f" (obs.: {sem_vinculo(v['observacoes'])})"
        linhas.append(f"- {linha}")
    rotulo = f"idades em {referencia.isoformat()}" + ("" if esboco.get("inicio") else ", hoje: recalcule quando houver data")
    return f"Perfil da família ({rotulo}):\n" + ("\n".join(linhas) or "- (perfil não cadastrado: pergunte quem vai e as idades)")


def viagens_passadas(passadas: list[dict]) -> str:
    blocos = []
    for v in passadas:
        custos = v.get("custos") or []
        total = sum(float(c.get("pago") or c.get("maximo") or c.get("minimo") or 0) for c in custos)
        itens = "; ".join(f"{c['item']}: R$ {float(c.get('pago') or c.get('maximo') or c.get('minimo') or 0):,.0f}" for c in custos)
        blocos.append(f"{v['nome']} ({v.get('destino') or ''}, {v.get('inicio')} a {v.get('fim')}): {v.get('resumo') or ''}\nCustos reais, total R$ {total:,.0f}: {itens}")
    return "\n\n".join(blocos) or "(nenhuma viagem passada no portal)"


def pedido_de_conversa(rascunho: dict, mensagens: list[dict], viajantes: list[dict], passadas: list[dict], hoje: date) -> str:
    """Contexto da vez: perfil, viagens passadas, esboço atual e a conversa recente. A última mensagem é a da família."""
    esboco = rascunho.get("esboco") or {}
    conversa = "\n".join(f'<mensagem_da_familia autor="{m.get("autor") or "família"}">{m["texto"]}</mensagem_da_familia>' if m["papel"] == "familia" else f"Você: {m['texto']}" for m in mensagens[-HISTORICO:])
    return (
        f"Hoje é {hoje.isoformat()}. Etapa atual: {rascunho.get('etapa') or 'entender'}.\n\n"
        f"{perfil_da_familia(viajantes, esboco, hoje)}\n\n"
        f"<viagens_passadas>\n{viagens_passadas(passadas)}\n</viagens_passadas>\n\n"
        f"Esboço atual (JSON):\n{json.dumps(esboco, ensure_ascii=False, default=str)}\n\n"
        f"Conversa (a última mensagem é a que você responde agora):\n{conversa}"
    )


def _fontes(esboco: dict) -> set[str]:
    return {x.get("fonte") for chave in ("atencao", "opcoes") for x in esboco.get(chave) or [] if x.get("fonte")}


def conferir_fontes(esboco: Esboco, resultados_de_busca: list[str], esboco_anterior: dict) -> Esboco:
    """Só fica link que apareceu numa busca desta vez ou que já estava no esboço: o modelo não inventa fonte.

    Item de atenção sem fonte conferida nunca fica como confirmado (lição de Foz: requisito legal só vale
    confirmado no órgão emissor).
    """
    vistas = _fontes(esboco_anterior)
    textos = "\n".join(resultados_de_busca)
    for item in [*esboco.atencao, *esboco.opcoes]:
        if item.fonte and item.fonte not in vistas and item.fonte not in textos:
            item.fonte = None
    for item in esboco.atencao:
        if not item.fonte:
            item.confirmado = False
    return esboco


def titulo_do_esboco(esboco: Esboco, atual: str) -> str:
    return (esboco.titulo or esboco.destino or atual or "Viagem nova")[:80]
