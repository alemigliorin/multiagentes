from functools import cache
from pathlib import Path

PASTA_PROMPTS = Path(__file__).resolve().parent.parent / "prompts"


@cache
def ler_prompt(nome: str) -> str:
    return (PASTA_PROMPTS / f"{nome}.md").read_text(encoding="utf-8")
