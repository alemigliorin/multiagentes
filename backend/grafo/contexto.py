from dataclasses import dataclass


@dataclass
class Contexto:
    """Dados de cada execução: quem pediu e qual modelo o orquestrador deve usar."""

    usuario_id: str = "dev"
    modelo: str | None = None
