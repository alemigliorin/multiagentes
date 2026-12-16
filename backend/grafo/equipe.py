"""A equipe de especialistas do orquestrador: quem existe, como é criado e como é descrito para delegação."""

from collections.abc import Callable
from dataclasses import dataclass, field

from grafo.especialistas.base import criar_especialista
from grafo.ferramentas.busca import busca_profunda, busca_rapida
from grafo.ferramentas.documentos import ferramentas_documentos
from grafo.ferramentas.midia import ferramentas_midia
from grafo.ferramentas.transcricoes import ferramentas_transcricoes


@dataclass
class Servicos:
    """Acesso a dados que as ferramentas dos especialistas usam (repositórios do banco)."""

    transcricoes: object | None = None
    documentos: object | None = None
    embeddings: object | None = None
    midias: object | None = None
    armazem: object | None = None
    gerador: object | None = None  # None quando falta GOOGLE_API_KEY: as ferramentas avisam que a mídia está indisponível


@dataclass
class Especialista:
    nome: str
    rotulo: str
    descricao: str
    ferramentas: Callable[[Servicos], list] = field(default=lambda servicos: [])


EQUIPE: list[Especialista] = [
    Especialista(
        "pesquisador",
        "Pesquisador",
        "Delega ao Pesquisador uma busca de dados reais e atualizados na internet. NÃO use para documentos internos (PDFs) já carregados no sistema.",
        lambda servicos: [busca_rapida, busca_profunda],
    ),
    Especialista(
        "copywriter",
        "Copywriter",
        (
            "Delega ao Copywriter a escrita persuasiva (roteiros de Reels/TikTok, copies, funis) modelando o estilo de criadores da base de roteiros. "
            "É o único com acesso a essa base: acione-o também para saber quais criadores e roteiros existem. "
            "Passe na tarefa todo o contexto necessário (tema, pesquisa, criador escolhido, hook escolhido)."
        ),
        lambda servicos: [busca_rapida, *(ferramentas_transcricoes(servicos.transcricoes) if servicos.transcricoes else [])],
    ),
    Especialista(
        "juridico",
        "Jurídico",
        "Delega ao Jurídico a revisão de compliance de um texto, promessa ou anúncio (CDC, LGPD, CONAR, políticas de anúncios). Envie o texto completo a revisar.",
    ),
    Especialista(
        "criador_experts",
        "Criador de Experts",
        "Delega ao Criador de Experts a criação de Big Idea, persona, posicionamento, voz e matriz de conteúdo de um expert ou projeto.",
    ),
    Especialista(
        "agente_pdf",
        "Agente de PDF",
        ("Delega ao Agente de PDF consultas a documentos internos (PDFs) já carregados no sistema: relatórios, resultados financeiros, balanços. Use ANTES de pesquisar na internet quando o pedido citar relatórios, PDFs ou resultados de uma empresa em um período."),
        lambda servicos: ferramentas_documentos(servicos.documentos, servicos.embeddings) if servicos.documentos else [],
    ),
    Especialista(
        "criador_midia",
        "Criador de Mídia",
        ("Delega ao Criador de Mídia a criação de imagens e vídeos curtos, e a consulta de vídeos em produção (passe o ID do vídeo). Descreva o que deve aparecer, o tom visual e o formato (quadrado, horizontal ou vertical)."),
        lambda servicos: ferramentas_midia(servicos.midias, servicos.armazem, servicos.gerador) if servicos.midias else [],
    ),
]


def criar_equipe(servicos: Servicos, modelo=None, prontos: dict | None = None) -> dict:
    """Cria os agentes da equipe. `prontos` permite injetar especialistas já criados (usado nos testes)."""
    prontos = prontos or {}
    return {e.nome: prontos.get(e.nome) or criar_especialista(e.nome, e.ferramentas(servicos), modelo) for e in EQUIPE}
