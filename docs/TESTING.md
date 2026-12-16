# Estratégia de Testes

## Visão Geral

A estratégia é dividida em duas camadas complementares:

| Camada | Ferramenta | Quando usar |
|--------|-----------|-------------|
| Diagnóstico | Scripts manuais (`scripts/diagnostico/diag_*.py`) | Verificar integrações externas em tempo real |
| Automatizado | pytest (unit + integration) | CI/CD, antes de todo push |

---

## Scripts de Diagnóstico

Localizados em `backend/scripts/diagnostico/`, rodados como módulo a partir de `backend/`. Não fazem parte do pytest e requerem variáveis de ambiente reais no `.env`. Também há `diag_search_perf` (tempo da Tavily), `diag_media` (geração de imagem) e `diag_rotas` (lista as rotas).

### `diag_search` — Busca Web

Testa três camadas em sequência:
1. Conexão direta com a Tavily API
2. Agente Pesquisador (`agents/specialists.py` → `get_pesquisador()`)
3. Orquestrador delegando para o Pesquisador (`agents/orchestrator.py`)

### `diag_orq` — Orquestrador

Envia uma mensagem diretamente para o orquestrador (`orquestrador.run(...)`). Útil para testar delegação para o Criador de Mídia ou outros agentes.

### `diag_db_conn` — Banco de Dados

Verifica conectividade com o PostgreSQL via `settings.SUPABASE_DB_URL` usando `psycopg2`.

### `diag_pdf_init` — RAG / PgVector

Chama `get_pdf_knowledge()` de `knowledge/pdf_knowledge.py` e verifica se a base inicializa sem erros.

### Como rodar

```bash
cd backend
SKIP_PDF_LOAD=1 uv run python -m scripts.diagnostico.diag_search
SKIP_PDF_LOAD=1 uv run python -m scripts.diagnostico.diag_orq
uv run python -m scripts.diagnostico.diag_db_conn
uv run python -m scripts.diagnostico.diag_pdf_init
```

No PowerShell, defina a variável antes: `$env:SKIP_PDF_LOAD="1"`.

> `SKIP_PDF_LOAD=1` ignora o carregamento do RAG quando não é o foco do teste.

---

## Testes Automatizados (pytest)

```
backend/tests/
├── conftest.py                        # Fixtures globais (env vars mock, VCR config, tmp_dir)
├── unit/
│   ├── test_get_model.py              # agents/factory.py — get_model() para cada provider
│   ├── test_cors.py                   # config/cors.py — parse_allowed_origins()
│   ├── test_media_tools.py            # media_tools.py
│   ├── test_reels_tools.py            # reels_tools.py
│   └── test_transcripter.py          # transcripter.py
└── integration/
    ├── test_api.py                    # Endpoints principais (health, CORS, OPTIONS)
    ├── test_uploads.py                # POST /upload-pdf e /upload-video
    └── cassettes/                     # Respostas gravadas para VCR
```

### Fixtures globais (`conftest.py`)

- **`mock_env`** (autouse): Define variáveis de ambiente falsas para todos os testes. Evita uso de chaves reais.
- **`vcr_config`**: Filtra headers sensíveis das gravações VCR.
- **`tmp_dir`**: Diretório temporário para testes que escrevem arquivos.
- **`sample_transcriptions`**: Dicionário de exemplo para testes de reels.

### Como rodar

```bash
cd backend

# Todos os testes
uv run pytest

# Com cobertura
uv run pytest --cov=. --cov-report=term-missing

# Apenas unitários
uv run pytest tests/unit/ -v

# Apenas integração
uv run pytest tests/integration/ -v

# Teste específico
uv run pytest tests/unit/test_cors.py -v
```

### Configuração (`pyproject.toml`)

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]         # Permite imports como "from agents.factory import ..."
addopts = "-v --tb=short"

[tool.coverage.run]
omit = ["main.py", "scripts/*", "tests/*"]
```

> **Nota para o IDE:** O IDE pode mostrar erros de import nos arquivos de teste porque não lê `pythonpath` do pytest. Os testes funcionam corretamente via `uv run pytest`. Para corrigir no IDE, configure o interpretador Python para apontar para `backend/.venv`.

---

## Qualidade de Código

```bash
# Windows — todos os checks de uma vez: quality.bat

# Individual
cd backend
uv run ruff check . --exclude .venv     # Linting
uv run ruff format .                    # Formatação
uv run bandit -r . -x .venv,tests/ -ll  # Segurança
uv run pip-audit                        # CVEs nas dependências
```

---

## CI/CD

O GitHub Actions executa em todo push para `main`:

1. `ruff check` — linting
2. `bandit` — análise de segurança
3. `pytest` — suite completa
4. Build das imagens Docker

Se qualquer etapa falhar, o build é bloqueado e as imagens não são publicadas no GHCR.

---

## Cobertura dos Testes

### O que está coberto

| Módulo | Tipo | Status |
|--------|------|--------|
| `agents/factory.py` — `get_model()` | Unit | 9 casos |
| `config/cors.py` — `parse_allowed_origins()` | Unit | 10 casos |
| `routers/uploads.py` — PDF e vídeo | Integration | 7 casos |
| `routers/health.py` | Integration | 2 casos |
| CORS preflight | Integration | 2 casos |
| `grafo/` — orquestrador, delegação, memória, troca de modelo, busca | Unit (`tests/grafo/`) | 14 casos |
| `servidor_v2.py` — login obrigatório, isolamento entre usuários, eventos SSE, validação, limites, CORS | Integration (`tests/grafo/`) | 19 casos |
| `api_v2/` — validação de token, limites de uso, registro de conversas | Unit (`tests/api_v2/`) | 15 casos |
| `grafo/equipe.py`, `dados/transcricoes.py`, importação de transcrições | Unit (`tests/grafo/test_equipe.py`) | 6 casos |
| Documentos: leitura de PDF, trechos, busca por usuário, rotas, limites de upload, migração | Unit + Integration (`tests/grafo/test_documentos.py`) | 11 casos |
| Mídia e transcrições: imagem, vídeo em etapas, isolamento por usuário, sem chave, rotas | Unit + Integration (`tests/grafo/test_midia.py`) | 11 casos |

### Testes do backend v2 (`tests/grafo/`)

Rodam com `asyncio_mode = "auto"` (testes `async def` não precisam de marcação). Usam um modelo simulado (`ModeloFalso`, respostas pré-definidas) e memória em RAM (`InMemorySaver`): não chamam OpenAI, Anthropic, Tavily nem o Supabase. A fixture autouse `sem_chaves_reais` troca as chaves das configurações por valores falsos, porque `settings` já carregou o `.env` real quando o teste começa. Para um teste novo do grafo, use a fixture `criar_grafo(*respostas)` passando as mensagens que o modelo deve devolver.

Os testes de autenticação (`tests/api_v2/tokens.py`) geram uma chave EC na hora e assinam tokens no mesmo formato do Supabase; a busca das chaves públicas é substituída por `JwksFalso`. Nenhum teste fala com o Supabase. Os testes de documentos geram PDFs mínimos (`tests/grafo/pdf_teste.py`) e usam `EmbeddingsFalsos`, determinísticos e sem chamar a OpenAI.

### Próximos testes a implementar

| Módulo | Teste | Prioridade |
|--------|-------|-----------|
| `middleware/auth_logging.py` | Token inválido → 401; OPTIONS → passa sem auth | Alta |
| `agents/specialists.py` | Lazy-load instancia agente apenas na primeira chamada | Média |
| `knowledge/pdf_knowledge.py` | `SKIP_PDF_LOAD=1` retorna None; conectado retorna instância | Média |
| `agents/factory.py` — `create_agent()` | Agente criado com instruções lidas do arquivo `.md` | Média |
