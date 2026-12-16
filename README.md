# Multiagentes — Plataforma de Agentes de IA

Sistema de múltiplos agentes de IA especializados, orquestrados de forma inteligente para executar tarefas complexas de pesquisa, geração de conteúdo, análise jurídica, criação de mídia e análise de documentos.

## Visão Geral

| Camada | Tecnologia | Porta |
|--------|-----------|-------|
| Backend (API) | Python, FastAPI, LangGraph | 8000 |
| Frontend | Next.js 16, React 18, TypeScript | 3000 |
| Portal de viagens ([`viagens/`](viagens/README.md)) | Site estático (HTML, JS), nginx | 80 (só em produção) |
| Banco de Dados | Supabase (Auth, Postgres com pgvector, Storage) | — |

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
| `test.bat` | Roda o pytest com cobertura (Windows) |
| `backend/scripts/conversar.py` | Chat de terminal com a API (faz login com a sua conta) |
| `backend/scripts/migracoes/` | Importação das transcrições antigas (`transcricoes.json`) para o banco |
| `quality.bat` | Linting, segurança e auditoria de deps (Windows) |
| `scripts/deploy.sh` | Roda na VPS: sobe uma versão já publicada (normalmente chamado pelo GitHub Actions) |

## Testes

```bash
cd backend
uv run pytest
```

Nenhum teste chama serviços reais. Detalhes em [docs/TESTING.md](docs/TESTING.md).

## Do PR à produção

1. Abra um PR para a `main`: o GitHub roda os testes do que mudou (e monta as imagens Docker, se o PR mexer nelas).
2. Faça o merge: o GitHub testa de novo, publica as imagens e pede a sua aprovação.
3. Aprove: a VPS baixa e sobe a versão nova; o deploy confere `/health` e o site.

Detalhes, volta de versão e configuração em [docs/DEPLOY.md](docs/DEPLOY.md#deploy-contínuo--github-actions).


## Stack Resumida

**Backend:** Python · FastAPI · LangGraph / LangChain · OpenAI · Anthropic · Google GenAI · Tavily · Supabase · pgvector

**Frontend:** Next.js · React · TypeScript · Tailwind CSS · Zustand · Radix UI · Framer Motion

**DevOps:** Docker · GitHub Actions · GHCR · Hostinger VPS
