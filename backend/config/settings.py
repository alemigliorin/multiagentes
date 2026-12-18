from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração do backend, lida das variáveis de ambiente e do .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # API Keys
    OPENAI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    GOOGLE_API_KEY: str | None = None
    TAVILY_API_KEY: str | None = None
    TAVILY_TIMEOUT_RAPIDA: int = 60
    TAVILY_TIMEOUT_PROFUNDA: int = 300

    # Supabase Configuration
    SUPABASE_URL: str | None = None
    SUPABASE_KEY: str | None = None
    SUPABASE_DB_URL: str | None = None

    # App Configuration
    CORS_ORIGINS: str = "https://multiagentes.migliorinlabs.cloud,https://api.migliorinlabs.cloud,http://localhost:3001,http://localhost:3000,http://127.0.0.1:3001"

    # Model Defaults
    DEFAULT_MODEL_ID: str = "gpt-5.4-nano"
    ORCHESTRATOR_MODEL_ID: str = "gpt-5.4-mini"

    # Portal de viagens (Planejador de Viagens)
    VIAGENS_ORIGEM: str = "https://viagens.migliorinlabs.cloud"  # somada às CORS_ORIGINS: o .env da VPS não precisa mudar
    VIAGENS_MODEL_ID: str = "gpt-5.4-mini"
    VIAGENS_LIMITE_DIARIO: int = 20
    VIAGENS_CONVERSAS_DIA: int = 10  # montagem guiada (3c): conversas novas por pessoa em 24 horas
    VIAGENS_MENSAGENS_DIA: int = 150  # montagem guiada: mensagens por pessoa em 24 horas (uma de cada vez)
    VIAGENS_MENSAGENS_RASCUNHO: int = 60  # montagem guiada: mensagens da família por rascunho


settings = Settings()
