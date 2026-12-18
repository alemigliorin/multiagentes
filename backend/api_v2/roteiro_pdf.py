"""Roteiro da viagem em PDF: o mesmo arquivo para o portal e para o Hermes.

Monta, a partir do que está no banco, uma capa com o resumo e as reservas e depois um dia por página,
com as atividades e as reservas daquele dia (código e contato incluídos: é o que se usa sem internet; links ficam de fora, porque no papel não abrem).
Usa as fontes padrão do PDF (Latin-1): acentos do português e do espanhol saem certos, emoji é descartado.
"""

import re
import unicodedata
from datetime import date, datetime

from fpdf import FPDF
from fpdf.enums import XPos, YPos

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

# Pontuação tipográfica comum que fica fora do Latin-1
TROCAS = str.maketrans({"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"', "…": "...", "•": "·", "→": "->", "\u00a0": " "})

COR_TEXTO = (31, 41, 51)
COR_SUAVE = (90, 102, 114)
COR_DESTAQUE = (31, 111, 235)
COR_FUNDO = (241, 245, 249)


def _limpar(texto) -> str:
    if texto is None:
        return ""
    return str(texto).translate(TROCAS).encode("latin-1", "ignore").decode("latin-1").strip()


def _data(valor) -> date | None:
    if valor is None or isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def data_longa(valor) -> str:
    d = _data(valor)
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}" if d else ""


def data_do_dia(valor) -> str:
    d = _data(valor)
    return f"{SEMANA[d.weekday()]}, {d.day} de {MESES[d.month - 1]}" if d else ""


def periodo(inicio, fim) -> str:
    i, f = _data(inicio), _data(fim)
    if i and f:
        if (i.year, i.month) == (f.year, f.month):
            return f"{i.day} a {f.day} de {MESES[f.month - 1]} de {f.year}"
        return f"{data_longa(i)} a {data_longa(f)}"
    return data_longa(i or f)


class _Documento(FPDF):
    def __init__(self, viagem: str, gerado_em: datetime):
        super().__init__(format="A4")
        self.viagem = viagem
        self.gerado_em = gerado_em
        self.set_margins(18, 18, 18)
        self.set_auto_page_break(True, margin=18)
        self.set_title(f"Roteiro - {viagem}")
        self.set_creator("Nossas viagens")

    def footer(self):
        self.set_y(-12)
        self.set_font("helvetica", "", 8)
        self.set_text_color(*COR_SUAVE)
        rodape = f"{self.viagem} · gerado em {self.gerado_em:%d/%m/%Y %H:%M} · página {self.page_no()} de {{nb}}"
        self.cell(0, 5, _limpar(rodape), align="C")

    # blocos de texto
    def titulo(self, texto: str, tamanho: int = 22):
        self.set_font("helvetica", "B", tamanho)
        self.set_text_color(*COR_TEXTO)
        self.multi_cell(0, tamanho * 0.5, _limpar(texto), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def linha(self, texto: str, tamanho: float = 10.5, estilo: str = "", cor=COR_TEXTO, altura: float = 5.5):
        if not _limpar(texto):
            return
        self.set_font("helvetica", estilo, tamanho)
        self.set_text_color(*cor)
        self.multi_cell(0, altura, _limpar(texto), align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def secao(self, texto: str):
        self.ln(4)
        self.set_font("helvetica", "B", 12)
        self.set_text_color(*COR_DESTAQUE)
        self.cell(0, 7, _limpar(texto), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*COR_DESTAQUE)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(2)

    def dica(self, texto: str):
        if not _limpar(texto):
            return
        self.ln(2)
        self.set_fill_color(*COR_FUNDO)
        self.set_font("helvetica", "I", 10)
        self.set_text_color(*COR_TEXTO)
        self.multi_cell(0, 5.5, _limpar(f"Dica: {texto}"), align="L", fill=True, padding=2.5, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def item_com_hora(self, hora: str, texto: str, negrito: bool = False):
        """Hora numa coluna estreita à esquerda e o texto, que pode quebrar em várias linhas, ao lado."""
        largura_hora = 16
        if self.will_page_break(6):
            self.add_page()
        y = self.get_y()
        self.set_font("helvetica", "B", 10.5)
        self.set_text_color(*COR_DESTAQUE)
        self.cell(largura_hora, 5.5, _limpar(hora))
        self.set_xy(self.l_margin + largura_hora, y)
        self.set_font("helvetica", "B" if negrito else "", 10.5)
        self.set_text_color(*COR_TEXTO)
        self.multi_cell(0, 5.5, _limpar(texto), align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1)

    def reserva(self, r: dict, com_data: bool = False):
        cabeca = " · ".join(p for p in [data_do_dia(r.get("data")) if com_data else "", _limpar(r.get("hora")), _limpar(r.get("tipo"))] if p)
        self.item_com_hora("", f"{r.get('titulo') or ''}" + (f" ({cabeca})" if cabeca else ""), negrito=True)
        detalhes = [
            ("Situação", r.get("situacao")),
            ("Código", r.get("codigo")),
            ("Contato", r.get("contato")),
            ("Nota", r.get("nota")),
        ]
        for rotulo, valor in detalhes:
            if _limpar(valor):
                self.set_x(self.l_margin + 16)
                self.set_font("helvetica", "", 9.5)
                self.set_text_color(*COR_SUAVE)
                self.multi_cell(0, 5, _limpar(f"{rotulo}: {valor}"), align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1.5)


def _reservas_por_dia(reservas: list[dict]) -> tuple[dict, list[dict]]:
    por_dia: dict = {}
    sem_data = []
    for r in reservas:
        d = _data(r.get("data"))
        if d:
            por_dia.setdefault(d, []).append(r)
        else:
            sem_data.append(r)
    return por_dia, sem_data


def _pagina_do_dia(pdf: _Documento, numero: int, dia: dict, reservas: list[dict]):
    pdf.add_page()
    pdf.linha(f"Dia {numero} · {data_do_dia(dia.get('data'))}", tamanho=10.5, estilo="B", cor=COR_DESTAQUE)
    pdf.titulo(dia.get("titulo") or data_do_dia(dia.get("data")), tamanho=18)
    pdf.linha(dia.get("local"), cor=COR_SUAVE)
    pdf.dica(dia.get("dica"))
    atividades = dia.get("atividades") or []
    if atividades:
        pdf.secao("Programação")
        for a in atividades:
            pdf.item_com_hora(a.get("hora") or "", a.get("texto") or "", negrito=bool(a.get("destaque")))
    if reservas:
        pdf.secao("Reservas do dia")
        for r in reservas:
            pdf.reserva(r)
    if not atividades and not reservas:
        pdf.ln(4)
        pdf.linha("Dia livre, sem atividades cadastradas.", cor=COR_SUAVE)


def gerar_roteiro(viagem: dict, dia: date | None = None, agora: datetime | None = None) -> bytes:
    """PDF do roteiro inteiro (capa + um dia por página) ou, com `dia`, só a página daquele dia.

    Levanta KeyError se `dia` não estiver entre os dias da viagem.
    """
    agora = agora or datetime.now()
    dias = sorted(viagem.get("dias") or [], key=lambda d: _data(d.get("data")) or date.max)
    reservas_do_dia, sem_data = _reservas_por_dia(viagem.get("reservas") or [])
    pdf = _Documento(_limpar(viagem.get("nome")) or "Viagem", agora)

    if dia is not None:
        numero = next((i for i, d in enumerate(dias, 1) if _data(d.get("data")) == dia), None)
        if numero is None:
            raise KeyError(str(dia))
        _pagina_do_dia(pdf, numero, dias[numero - 1], reservas_do_dia.get(dia, []))
        return bytes(pdf.output())

    pdf.add_page()
    pdf.linha("Roteiro da viagem", estilo="B", cor=COR_DESTAQUE)
    pdf.titulo(viagem.get("nome") or "Viagem", tamanho=24)
    pdf.ln(1)
    pdf.linha(" · ".join(p for p in [_limpar(viagem.get("destino")), periodo(viagem.get("inicio"), viagem.get("fim"))] if p), tamanho=12, cor=COR_SUAVE)
    pdf.ln(2)
    pdf.linha(viagem.get("resumo"))

    if dias:
        pdf.secao("Dia a dia")
        for i, d in enumerate(dias, 1):
            pdf.item_com_hora(f"Dia {i}", " · ".join(p for p in [data_do_dia(d.get("data")), _limpar(d.get("titulo")), _limpar(d.get("local"))] if p))

    todas = [r for d in sorted(reservas_do_dia) for r in reservas_do_dia[d]] + sem_data
    if todas:
        pdf.secao("Reservas")
        for r in todas:
            pdf.reserva(r, com_data=True)

    for i, d in enumerate(dias, 1):
        _pagina_do_dia(pdf, i, d, reservas_do_dia.get(_data(d.get("data")), []))
    return bytes(pdf.output())


def nome_do_arquivo(viagem: dict, dia: date | None = None) -> str:
    base = unicodedata.normalize("NFKD", viagem.get("nome") or "viagem").encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or "viagem"
    return f"roteiro-{base}{f'-{dia.isoformat()}' if dia else ''}.pdf"
