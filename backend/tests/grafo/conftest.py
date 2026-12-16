import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

import grafo.orquestrador
from grafo import modelos
from grafo.especialistas.pesquisador import criar_pesquisador
from grafo.orquestrador import criar_orquestrador


class ModeloFalso(FakeMessagesListChatModel):
    """Modelo simulado: devolve as respostas na ordem e aceita ferramentas."""

    def bind_tools(self, tools, **kwargs):
        return self


def chamada_pesquisador(tarefa: str, id_: str = "c1") -> AIMessage:
    return AIMessage("", tool_calls=[{"name": "acionar_pesquisador", "args": {"tarefa": tarefa}, "id": id_}])


@pytest.fixture(autouse=True)
def sem_chaves_reais(monkeypatch):
    """Os testes nunca chamam APIs reais: as configurações já carregaram o .env, então as chaves são trocadas aqui."""
    for chave in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "TAVILY_API_KEY"):
        monkeypatch.setattr(modelos.settings, chave, "chave-de-teste")
    modelos.obter_modelo.cache_clear()
    yield
    modelos.obter_modelo.cache_clear()


@pytest.fixture
def pesquisador_falso():
    return criar_pesquisador(modelo=ModeloFalso(responses=[AIMessage("Dólar a R$ 5,00 (fonte: BCB).")]), ferramentas=[])


@pytest.fixture
def criar_grafo(pesquisador_falso, monkeypatch):
    def _criar(*respostas: AIMessage, pesquisador=None):
        modelo = ModeloFalso(responses=list(respostas))
        # a troca de modelo por conversa também usa o modelo simulado
        monkeypatch.setattr(grafo.orquestrador, "obter_modelo", lambda modelo_id: modelo)
        return criar_orquestrador(checkpointer=InMemorySaver(), modelo=modelo, pesquisador=pesquisador or pesquisador_falso)

    return _criar
