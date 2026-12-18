"""Roteiro em PDF: o gerador e a rota /v2/viagens/{id}/roteiro.pdf, com viagem em memória (sem banco nem APIs reais)."""

import io
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from api_v2.conversas import ConversasEmMemoria
from api_v2.roteiro_pdf import gerar_roteiro, nome_do_arquivo, periodo
from dados.viagens import ViagensEmMemoria
from main import criar_app
from tests.api_v2.tokens import ChaveTeste, verificador_de_teste

VIAGEM_ID = "5f0c2a1e-1111-4222-8333-444455556666"
VIAGEM = {
    "nome": "Uruguai – verão",
    "destino": "Montevidéu",
    "inicio": date(2027, 2, 6),
    "fim": date(2027, 2, 8),
    "resumo": "Praia e cidade 🌞",
    "dias": [
        {
            "data": date(2027, 2, 6),
            "titulo": "Chegada",
            "local": "Montevidéu",
            "dica": "Câmbio só o necessário",
            "atividades": [{"hora": "10:30", "texto": "Voo GRU → MVD", "destaque": True}],
        },
        {"data": date(2027, 2, 7), "titulo": "Cidade Velha", "local": "Montevidéu", "dica": None, "atividades": []},
    ],
    "reservas": [
        {"tipo": "hotel", "titulo": "Hotel Rambla", "situacao": "pago", "data": date(2027, 2, 6), "hora": "15:00", "codigo": "HTL-998", "contato": "+598 0000", "link": "https://reserva.exemplo/abc", "nota": None},
        {"tipo": "seguro", "titulo": "Seguro viagem", "situacao": "a reservar", "data": None, "hora": None, "codigo": None, "contato": None, "link": None, "nota": "Família toda"},
    ],
    "tarefas": [{"grupo": "Documentos", "titulo": "Tarefa secreta", "prazo": None, "nota": None, "feito": False}],
    "custos": [{"item": "Custo secreto", "minimo": 1, "maximo": 2, "pago": None, "estimado": True}],
}


def texto_do_pdf(conteudo: bytes) -> list[str]:
    return [p.extract_text() for p in PdfReader(io.BytesIO(conteudo)).pages]


def test_roteiro_inteiro_tem_capa_e_um_dia_por_pagina():
    paginas = texto_do_pdf(gerar_roteiro(VIAGEM, agora=datetime(2026, 12, 18, 9, 0)))
    assert len(paginas) == 3
    capa = paginas[0]
    assert "Uruguai - verão" in capa and "6 a 8 de fevereiro de 2027" in capa
    assert "HTL-998" in capa and "+598 0000" in capa  # código e contato vão no PDF
    assert "Seguro viagem" in capa  # reserva sem data entra na capa
    assert "reserva.exemplo" not in capa and "Link" not in capa  # link não abre no papel
    assert "gerado em 18/12/2026 09:00" in capa
    assert "Dia 1 · sábado, 6 de fevereiro" in paginas[1] and "Voo GRU -> MVD" in paginas[1]
    assert "Hotel Rambla" in paginas[1] and "Câmbio só o necessário" in paginas[1]
    assert "Dia livre" in paginas[2]


def test_roteiro_de_um_dia_traz_so_aquele_dia():
    paginas = texto_do_pdf(gerar_roteiro(VIAGEM, date(2027, 2, 7)))
    assert len(paginas) == 1
    assert "Cidade Velha" in paginas[0] and "Chegada" not in paginas[0] and "Hotel Rambla" not in paginas[0]


def test_dia_fora_da_viagem():
    with pytest.raises(KeyError):
        gerar_roteiro(VIAGEM, date(2027, 3, 1))


def test_auxiliares():
    assert periodo(date(2027, 1, 30), date(2027, 2, 2)) == "30 de janeiro de 2027 a 2 de fevereiro de 2027"
    assert nome_do_arquivo(VIAGEM) == "roteiro-uruguai-verao.pdf"
    assert nome_do_arquivo(VIAGEM, date(2027, 2, 6)) == "roteiro-uruguai-verao-2027-02-06.pdf"


@pytest.fixture
def chave():
    return ChaveTeste()


@pytest.fixture
def cliente(chave):
    app = criar_app(
        grafo=object(),
        conversas=ConversasEmMemoria(),
        verificador=verificador_de_teste(chave),
        viagens=ViagensEmMemoria({VIAGEM_ID: VIAGEM}),
        planejador=object(),
    )
    with TestClient(app) as c:
        yield c


def cabecalho(chave, apps=("viagens",)):
    return {"Authorization": f"Bearer {chave.token(app_metadata={'apps': list(apps)})}"}


def baixar(cliente, cabecalhos=None, viagem_id=VIAGEM_ID, **params):
    return cliente.get(f"/v2/viagens/{viagem_id}/roteiro.pdf", headers=cabecalhos or {}, params=params)


def test_familia_baixa_o_pdf(cliente, chave):
    resposta = baixar(cliente, cabecalho(chave))
    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "application/pdf"
    assert resposta.headers["content-disposition"] == 'attachment; filename="roteiro-uruguai-verao.pdf"'
    texto = "".join(texto_do_pdf(resposta.content))
    assert "HTL-998" in texto
    assert "Tarefa secreta" not in texto and "Custo secreto" not in texto


def test_conta_so_de_leitura_baixa_o_pdf_mas_nao_analisa(cliente, chave):
    hermes = cabecalho(chave, apps=("viagens-leitura",))
    assert baixar(cliente, hermes).status_code == 200
    assert cliente.post(f"/v2/viagens/{VIAGEM_ID}/analise", json={"tipo": "revisao"}, headers=hermes).status_code == 403


def test_pdf_de_um_dia(cliente, chave):
    resposta = baixar(cliente, cabecalho(chave), dia="2027-02-06")
    assert resposta.status_code == 200
    assert 'filename="roteiro-uruguai-verao-2027-02-06.pdf"' in resposta.headers["content-disposition"]
    assert len(texto_do_pdf(resposta.content)) == 1


def test_dia_fora_da_viagem_e_404(cliente, chave):
    resposta = baixar(cliente, cabecalho(chave), dia="2027-03-01")
    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Esse dia não está no roteiro da viagem"


def test_dia_invalido_e_422(cliente, chave):
    assert baixar(cliente, cabecalho(chave), dia="amanha").status_code == 422


def test_viagem_inexistente_e_404(cliente, chave):
    assert baixar(cliente, cabecalho(chave), viagem_id="00000000-0000-4000-8000-000000000000").status_code == 404


def test_sem_permissao_de_viagens(cliente, chave):
    resposta = baixar(cliente, cabecalho(chave, apps=("multiagentes",)))
    assert resposta.status_code == 403


def test_pdf_exige_token(cliente):
    assert baixar(cliente).status_code == 401
