from dataclasses import dataclass, field


@dataclass
class Contexto:
    """Dados de cada execução: quem pediu, com qual token e qual modelo o orquestrador deve usar. Não é gravado no checkpoint."""

    usuario_id: str = "dev"
    modelo: str | None = None
    token: str | None = field(default=None, repr=False)
