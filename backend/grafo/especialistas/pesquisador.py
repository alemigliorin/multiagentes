from langchain_core.language_models import BaseChatModel

from grafo.especialistas.base import criar_especialista
from grafo.ferramentas.busca import busca_profunda, busca_rapida


def criar_pesquisador(modelo: BaseChatModel | None = None, ferramentas: list | None = None):
    return criar_especialista("pesquisador", ferramentas if ferramentas is not None else [busca_rapida, busca_profunda], modelo)
