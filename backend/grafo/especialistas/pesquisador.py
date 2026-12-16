from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel

from config.settings import settings
from grafo.ferramentas.busca import busca_profunda, busca_rapida
from grafo.modelos import obter_modelo
from grafo.prompts import ler_prompt


def criar_pesquisador(modelo: BaseChatModel | None = None, ferramentas: list | None = None):
    return create_agent(
        modelo or obter_modelo(settings.DEFAULT_MODEL_ID),
        tools=ferramentas if ferramentas is not None else [busca_rapida, busca_profunda],
        system_prompt=ler_prompt("pesquisador"),
        name="pesquisador",
    )
