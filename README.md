# Multiagentes — Plataforma de Agentes de IA

Sistema de múltiplos agentes de IA especializados, orquestrados de forma inteligente para executar tarefas complexas de pesquisa, geração de conteúdo, análise jurídica, criação de mídia e análise de documentos.

## Visão Geral

| Camada | Tecnologia | Porta |
|--------|-----------|-------|
| Backend (API) | Python, FastAPI, Agno | 8000 |
| Frontend | Next.js 16, React 18, TypeScript | 3000 |
| Banco de Dados | Supabase (Auth + DB) + PgVector | — |

## Documentação

- [Arquitetura](docs/ARCHITECTURE.md) — Estrutura do sistema, agentes e fluxo de dados
- [Funcionalidades](docs/FUNCTIONALITIES.md) — Agentes, ferramentas e endpoints
- [Estratégia de Testes](docs/TESTING.md) — Tipos de testes, cobertura e como rodar
- [Deploy](docs/DEPLOY.md) — Ambientes, CI/CD e instruções para VPS

## Início Rápido

### Pré-requisitos

- Python 3.12+ com [uv](https://github.com/astral-sh/uv)
- Node.js 22 e [pnpm](https://pnpm.io)
- `backend/.env` (modelo em `backend/.env.example`) e `frontend/.env.local` (modelo em `frontend/.env.example`). Detalhes em [docs/DEPLOY.md](docs/DEPLOY.md#variáveis-de-ambiente)

### Rodar Localmente (Mac/Linux)

```bash
./start.sh
```

Inicia backend (porta 8000) e frontend (porta 3000) no mesmo terminal. `Ctrl+C` encerra os dois; `./stop.sh` libera as portas se algo ficar preso.

### Rodar Localmente (Windows)

```bat
start.bat
```

Inicia backend e frontend em janelas separadas. `stop.bat` encerra tudo.

### Rodar Manualmente

```bash
# Backend
cd backend
uv run main.py

# Frontend
cd frontend
pnpm dev
```

## Scripts Utilitários

| Script | O que faz |
|--------|-----------|
| `start.sh` / `start.bat` | Inicia backend + frontend (Mac/Linux / Windows) |
| `stop.sh` / `stop.bat` | Encerra os processos nas portas 8000 e 3000 |
| `backend/test.bat` | Roda o pytest com cobertura |
| `backend/servidor_v2.py` | API v2 em LangGraph (porta 8001, em migração) |
| `backend/scripts/conversar_v2.py` | Chat de terminal com a API v2 |
| `backend/scripts/diagnostico/` | Verificações manuais contra serviços reais (veja o README da pasta) |
| `quality.bat` | Linting, segurança e auditoria de deps |
| `scripts/validate-local.bat` | Simula build de produção localmente |

## Diagnóstico Rápido

```bash
cd backend

# Testa busca web (Tavily + Pesquisador + Orquestrador)
SKIP_PDF_LOAD=1 uv run python -m scripts.diagnostico.diag_search

# Testa conexão com banco de dados
uv run python -m scripts.diagnostico.diag_db_conn

# Testa inicialização do RAG (PDF Knowledge)
uv run python -m scripts.diagnostico.diag_pdf_init
```

## Verificação Antes do Push

```powershell
.\scripts\verify-build.bat
```
*(Se tudo der certo no GitHub, não se esqueça de validar o Docker rodando `.\scripts\validate-local.bat` antes de puxar na Hostinger)*


## Stack Resumida

**Backend:** Python · FastAPI · Agno (migrando para LangGraph) · OpenAI · Anthropic · Google AI · Groq · Tavily · Supabase · PgVector · FFmpeg

**Frontend:** Next.js · React · TypeScript · Tailwind CSS · Zustand · Radix UI · Framer Motion

**DevOps:** Docker · GitHub Actions · GHCR · Hostinger VPS
