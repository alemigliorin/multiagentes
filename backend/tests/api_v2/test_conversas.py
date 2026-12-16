import pytest

from api_v2.conversas import ConversasEmMemoria, titulo_de


def test_titulo_resume_a_primeira_mensagem():
    assert titulo_de("  Qual a   cotação\ndo dólar? ") == "Qual a cotação do dólar?"
    longo = titulo_de("x" * 200)
    assert len(longo) == 80 and longo.endswith("…")


@pytest.mark.asyncio
async def test_registro_mantem_titulo_e_separa_usuarios():
    conversas = ConversasEmMemoria()
    await conversas.registrar("a", "c1", "Primeira pergunta")
    await conversas.registrar("a", "c1", "Outra mensagem")
    await conversas.registrar("b", "c2", "Do usuário B")

    lista_a = await conversas.listar("a")

    assert [(c["conversa_id"], c["titulo"]) for c in lista_a] == [("c1", "Primeira pergunta")]
    assert await conversas.existe("b", "c2")
    assert not await conversas.existe("a", "c2")


@pytest.mark.asyncio
async def test_apagar_so_a_propria():
    conversas = ConversasEmMemoria()
    await conversas.registrar("a", "c1", "oi")

    assert not await conversas.apagar("b", "c1")
    assert await conversas.apagar("a", "c1")
    assert not await conversas.existe("a", "c1")
