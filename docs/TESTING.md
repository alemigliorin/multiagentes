# Estratégia de Testes

## Visão Geral

| Camada | Ferramenta | Quando usar |
|--------|-----------|-------------|
| Automatizado | pytest (unit + integration) | CI/CD e antes de todo push |
| Manual | `scripts/conversar.py` e o frontend | Verificar com modelos, banco e serviços reais |

Os testes automatizados nunca chamam serviços reais: OpenAI, Anthropic, Google, Tavily, DuckDuckGo e Supabase são substituídos por versões falsas ou em memória.

## Testes Automatizados (pytest)

```
backend/tests/
├── conftest.py              # Troca as chaves de API do ambiente por valores falsos
├── api_v2/
│   ├── tokens.py            # Chave EC de teste, tokens no formato do Supabase, JwksFalso
│   ├── test_autenticacao.py
│   ├── test_conversas.py
│   └── test_limites.py
├── grafo/
│   ├── conftest.py          # ModeloFalso, fixtures criar_grafo e sem_chaves_reais
│   ├── pdf_teste.py         # Gera PDFs mínimos e EmbeddingsFalsos
│   ├── test_orquestrador.py
│   ├── test_busca.py
│   ├── test_modelos.py
│   ├── test_equipe.py
│   ├── test_documentos.py
│   ├── test_midia.py
│   ├── test_planejador_viagens.py
│   └── test_servidor.py
└── unit/
    └── test_cors.py
```

### Como funcionam

- Rodam com `asyncio_mode = "auto"`: testes `async def` não precisam de marcação.
- **Modelo:** `ModeloFalso` devolve respostas pré-definidas (inclusive chamadas de ferramenta). Para um teste novo do grafo, use a fixture `criar_grafo(*respostas)`.
- **Memória:** `InMemorySaver` no lugar do Postgres.
- **Chaves:** a fixture autouse `sem_chaves_reais` troca as chaves das configurações por valores falsos, porque `settings` já carregou o `.env` real quando o teste começa.
- **Login:** `tests/api_v2/tokens.py` gera uma chave EC na hora e assina tokens no mesmo formato do Supabase; a busca das chaves públicas é substituída por `JwksFalso`.
- **Dados:** cada repositório tem uma versão em memória com a mesma interface (`ConversasEmMemoria`, `TranscricoesEmMemoria`, `DocumentosEmMemoria`, `MidiasEmMemoria`, `ArmazemEmMemoria`, `ViagensEmMemoria`), injetada em `criar_app(...)` ou nas ferramentas.
- **Serviços externos:** `EmbeddingsFalsos` (determinísticos), `GeradorFalso` (imagem e vídeo) e `TranscritorFalso`.

### Como rodar

```bash
cd backend
uv run pytest                                   # todos
uv run pytest --cov=. --cov-report=term-missing # com cobertura (CI exige 75%)
uv run pytest tests/grafo/test_midia.py -k video
```

## Cobertura dos Testes

| Módulo | Tipo | Casos |
|--------|------|-------|
| `config/cors.py` | Unit (`tests/unit/`) | 10 |
| `api_v2/` — validação de token, permissão por app, limites de uso (por minuto e diário), registro de conversas | Unit (`tests/api_v2/`) | 25 |
| `grafo/` — orquestrador, delegação, memória, troca de modelo, busca | Unit (`test_orquestrador.py`, `test_busca.py`, `test_modelos.py`) | 14 |
| `grafo/equipe.py`, `dados/transcricoes.py`, importação de transcrições | Unit (`tests/grafo/test_equipe.py`) | 6 |
| Documentos: leitura de PDF, trechos, busca por usuário, rotas, limites de upload | Unit + Integration (`tests/grafo/test_documentos.py`) | 10 |
| Mídia e transcrições: imagem, vídeo em etapas, isolamento por usuário, sem chave, rotas | Unit + Integration (`tests/grafo/test_midia.py`) | 11 |
| Planejador de Viagens: busca e resposta estruturada, rota de análise (permissão `viagens`, 404, validação, limite diário, erro, CORS do portal) | Unit + Integration (`tests/grafo/test_planejador_viagens.py`) | 12 |
| `main.py` — login obrigatório, isolamento entre usuários, eventos SSE, validação, limites, CORS, versão no `/health`, 403 sem permissão | Integration (`tests/grafo/test_servidor.py`) | 21 |

### Próximos testes a implementar

| Módulo | Teste | Prioridade |
|--------|-------|-----------|
| `dados/*Postgres` | Repositórios contra um Postgres real (container) | Média |
| `grafo/midia/armazem.py` | `ArmazemSupabase` com respostas HTTP simuladas | Média |
| Frontend | Leitor de SSE (`conversar`) e `useConversa` | Média |

## Qualidade de Código

```bash
cd backend
uv run ruff check .                     # Linting
uv run ruff format .                    # Formatação
uv run bandit -r . -x .venv,tests/ -ll  # Segurança
uv run pip-audit                        # CVEs nas dependências
```

No Windows, `quality.bat` roda todos de uma vez.

## CI/CD

O GitHub Actions (`.github/workflows/`) roda os CIs em todo PR para `main` (quando o PR mexe na parte correspondente) e, na `main`, dentro do deploy (`deploy.yml`): nada é publicado se algum CI falhar.

1. Backend: `ruff format --check`, `ruff check`, `bandit`, `pip-audit` e `pytest` com cobertura mínima de 75%
2. Frontend: `pnpm run validate` (ESLint, Prettier, tipos), `pnpm run build`, `pnpm audit` e Playwright

O frontend usa Node 22 e o pnpm da versão fixada em `frontend/package.json` (campo `packageManager`). No CI, as variáveis do Supabase são falsas: o teste do Playwright confere que, sem login, a página inicial leva à tela de login.

Para rodar o mesmo localmente, dentro de `frontend/`:

```bash
pnpm run validate && pnpm run build && pnpm audit --audit-level=high
```

O Playwright precisa do Chromium dele (`pnpm exec playwright install chromium`, um download de cerca de 100 MB) e da porta 3000 livre: `pnpm exec playwright test`.
