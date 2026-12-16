import pytest


@pytest.fixture(autouse=True)
def mock_env(monkeypatch):
    """Garante que nenhuma chave real seja usada durante os testes."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-google-key")
    monkeypatch.setenv("TAVILY_API_KEY", "test-tavily-key")


@pytest.fixture
def tmp_dir(tmp_path):
    """Cria um diretório temporário para testes que precisem escrever arquivos reais."""
    return tmp_path
