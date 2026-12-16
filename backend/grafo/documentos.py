"""Leitura de PDFs, divisão em trechos e embeddings."""

import io

from langchain_openai import OpenAIEmbeddings
from pypdf import PdfReader

from config.settings import settings

MODELO_EMBEDDING = "text-embedding-3-small"
TAMANHO_TRECHO = 1500
SOBREPOSICAO = 200


class PdfInvalido(ValueError):
    pass


def ler_pdf(conteudo: bytes) -> list[str]:
    """Devolve o texto de cada página."""
    if not conteudo.startswith(b"%PDF"):
        raise PdfInvalido("O arquivo não é um PDF.")
    try:
        leitor = PdfReader(io.BytesIO(conteudo))
        return [(pagina.extract_text() or "").strip() for pagina in leitor.pages]
    except Exception as e:
        raise PdfInvalido(f"Não foi possível ler o PDF: {e}") from e


def dividir_em_trechos(paginas: list[str], tamanho: int = TAMANHO_TRECHO, sobreposicao: int = SOBREPOSICAO) -> list[tuple[int, str]]:
    """Divide cada página em trechos de até `tamanho` caracteres, com sobreposição, cortando em espaços quando possível."""
    trechos = []
    for numero, texto in enumerate(paginas, 1):
        texto = " ".join(texto.split())
        inicio = 0
        while inicio < len(texto):
            fim = min(inicio + tamanho, len(texto))
            if fim < len(texto):
                corte = texto.rfind(" ", inicio + tamanho // 2, fim)
                fim = corte if corte > 0 else fim
            trechos.append((numero, texto[inicio:fim].strip()))
            if fim >= len(texto):
                break
            inicio = max(fim - sobreposicao, inicio + 1)
    return [(p, t) for p, t in trechos if t]


def criar_embeddings() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(model=MODELO_EMBEDDING, api_key=settings.OPENAI_API_KEY)
