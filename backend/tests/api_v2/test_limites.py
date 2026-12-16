import pytest

from api_v2.limites import LimitadorUso, LimiteExcedido


class Relogio:
    def __init__(self):
        self.agora = 1000.0

    def __call__(self):
        return self.agora


@pytest.fixture
def relogio():
    return Relogio()


def test_uma_resposta_por_vez(relogio):
    limitador = LimitadorUso(relogio=relogio)
    limitador.iniciar("a")

    with pytest.raises(LimiteExcedido):
        limitador.iniciar("a")

    limitador.iniciar("b")
    limitador.finalizar("a")
    limitador.iniciar("a")


def test_limite_por_minuto(relogio):
    limitador = LimitadorUso(por_minuto=2, relogio=relogio)
    for _ in range(2):
        limitador.iniciar("a")
        limitador.finalizar("a")

    with pytest.raises(LimiteExcedido):
        limitador.iniciar("a")

    relogio.agora += 60
    limitador.iniciar("a")


def test_trava_esquecida_expira(relogio):
    limitador = LimitadorUso(duracao_maxima=600, relogio=relogio)
    limitador.iniciar("a")

    relogio.agora += 600
    limitador.iniciar("a")
