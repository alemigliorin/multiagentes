import pytest
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from grafo.modelos import ModeloInvalido, obter_modelo, validar_modelo


@pytest.mark.parametrize(("modelo_id", "classe"), [("gpt-5.4-mini", ChatOpenAI), ("claude-sonnet-5-5", ChatAnthropic)])
def test_obter_modelo_por_provedor(modelo_id, classe):
    assert isinstance(obter_modelo(modelo_id), classe)


@pytest.mark.parametrize("modelo_id", ["gpt-5-mini", "modelo-inexistente", ""])
def test_modelo_invalido(modelo_id):
    with pytest.raises(ModeloInvalido):
        validar_modelo(modelo_id)
