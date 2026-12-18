"""Limites de uso por usuário, para evitar gasto descontrolado das chaves de API.

Em memória: vale para um processo só, o que basta enquanto a API roda em uma instância.
"""

import time
from collections import defaultdict, deque


class LimiteExcedido(Exception):
    pass


class LimitadorUso:
    def __init__(self, por_minuto: int = 30, duracao_maxima: float = 600, relogio=time.monotonic):
        self.por_minuto = por_minuto
        self.duracao_maxima = duracao_maxima  # trava esquecida (ex.: cliente caiu antes do stream começar) expira sozinha
        self.relogio = relogio
        self._em_andamento: dict[str, float] = {}
        self._recentes: dict[str, deque[float]] = defaultdict(deque)

    def iniciar(self, usuario_id: str) -> None:
        agora = self.relogio()
        inicio = self._em_andamento.get(usuario_id)
        if inicio is not None and agora - inicio < self.duracao_maxima:
            raise LimiteExcedido("Já existe uma resposta em andamento. Aguarde ela terminar.")
        recentes = self._recentes[usuario_id]
        while recentes and agora - recentes[0] >= 60:
            recentes.popleft()
        if len(recentes) >= self.por_minuto:
            raise LimiteExcedido(f"Limite de {self.por_minuto} mensagens por minuto atingido.")
        recentes.append(agora)
        self._em_andamento[usuario_id] = agora

    def finalizar(self, usuario_id: str) -> None:
        self._em_andamento.pop(usuario_id, None)


class LimitadorDiario:
    """Análises do Planejador de Viagens: uma de cada vez por usuário e no máximo `por_dia` nas últimas 24 horas."""

    JANELA = 24 * 60 * 60

    def __init__(self, por_dia: int = 20, duracao_maxima: float = 600, relogio=time.monotonic, rotulo: str = "análises"):
        self.por_dia = por_dia
        self.rotulo = rotulo
        self.duracao_maxima = duracao_maxima
        self.relogio = relogio
        self._em_andamento: dict[str, float] = {}
        self._recentes: dict[str, deque[float]] = defaultdict(deque)

    def iniciar(self, usuario_id: str) -> None:
        agora = self.relogio()
        inicio = self._em_andamento.get(usuario_id)
        if inicio is not None and agora - inicio < self.duracao_maxima:
            raise LimiteExcedido("Já existe um pedido em andamento. Aguarde ele terminar.")
        recentes = self._recentes[usuario_id]
        while recentes and agora - recentes[0] >= self.JANELA:
            recentes.popleft()
        if len(recentes) >= self.por_dia:
            raise LimiteExcedido(f"Limite de {self.por_dia} {self.rotulo} em 24 horas atingido. Tente de novo mais tarde.")
        recentes.append(agora)
        self._em_andamento[usuario_id] = agora

    def finalizar(self, usuario_id: str) -> None:
        self._em_andamento.pop(usuario_id, None)
