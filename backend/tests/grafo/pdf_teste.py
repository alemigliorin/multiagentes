"""Gera PDFs mínimos com texto, para os testes."""

import hashlib


def gerar_pdf(*paginas: str) -> bytes:
    objetos = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for texto in paginas:
        conteudo = f"BT /F1 12 Tf 72 720 Td ({texto}) Tj ET".encode("latin-1")
        objetos.append(f"<< /Length {len(conteudo)} >>\nstream\n{conteudo.decode('latin-1')}\nendstream")
        objetos.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {len(objetos)} 0 R >>")
        kids.append(f"{len(objetos)} 0 R")
    objetos[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    saida, posicoes = b"%PDF-1.4\n", []
    for i, obj in enumerate(objetos, 1):
        posicoes.append(len(saida))
        saida += f"{i} 0 obj\n{obj}\nendobj\n".encode("latin-1")
    xref = len(saida)
    saida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    saida += "".join(f"{p:010d} 00000 n \n" for p in posicoes).encode()
    saida += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return saida


class EmbeddingsFalsos:
    """Embeddings determinísticos por palavras: textos com palavras em comum ficam próximos."""

    def _vetor(self, texto: str) -> list[float]:
        vetor = [0.0] * 32
        for palavra in texto.lower().split():
            vetor[int(hashlib.md5(palavra.encode(), usedforsecurity=False).hexdigest(), 16) % 32] += 1
        return vetor

    async def aembed_documents(self, textos: list[str]) -> list[list[float]]:
        return [self._vetor(t) for t in textos]

    async def aembed_query(self, texto: str) -> list[float]:
        return self._vetor(texto)
