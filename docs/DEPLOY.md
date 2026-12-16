# Deploy

## Ambientes

| Ambiente | Arquivo | Imagens |
|----------|---------|---------|
| Desenvolvimento | `docker-compose.yml` | Buildadas localmente com `--reload` |
| Produção | `docker-compose.prod.yml` | Buildadas localmente na Hostinger via código fonte |

---

## Variáveis de Ambiente

Crie `backend/.env` a partir de `backend/.env.example` (ou um `.env` na raiz: `start.sh` e `start.bat` copiam para `backend/` se necessário).

### Backend

```env
# OpenAI é obrigatória (modelos padrão, embeddings e transcrição)
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...   # opcional: modelos Claude
GOOGLE_API_KEY=AIza...         # opcional: imagens e vídeos do Criador de Mídia
TAVILY_API_KEY=tvly-...        # opcional: sem ela, a busca usa o DuckDuckGo

# Timeouts da API Tavily (em segundos, fallback DuckDuckGo)
TAVILY_TIMEOUT_RAPIDA=10
TAVILY_TIMEOUT_PROFUNDA=20

# Supabase
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_KEY=sb_publishable_...   # chave pública; nunca a secret/service_role
# Use o Session pooler: a conexão direta (db.xxxxx.supabase.co) é só IPv6 e falha em muitas redes
SUPABASE_DB_URL=postgresql://postgres.xxxxx:senha@aws-1-us-east-1.pooler.supabase.com:5432/postgres

# App
CORS_ORIGINS=http://localhost:3000,https://multiagentes.migliorinlabs.cloud

# Modelos (padrões)
ORCHESTRATOR_MODEL_ID=gpt-5.4-mini   # orquestrador, se o usuário não escolher outro
DEFAULT_MODEL_ID=gpt-5.4-nano        # especialistas

# LangSmith (opcional): envia o conteúdo das conversas para o painel da LangChain
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
```

### Supabase

Na primeira subida, o backend cria sozinho (de forma idempotente): o schema `langgraph`, as tabelas do checkpointer e as do sistema, o RLS de todas elas e o bucket privado `midia` com a política "cada usuário na própria pasta". Não há passo manual no painel, exceto:

- **Authentication → Sign In / Providers → Allow new users to sign up: desligado.** O acesso é só por convite (Authentication → Users → Invite).

### Frontend (injetado em build time)

Em desenvolvimento, crie `frontend/.env.local` a partir de `frontend/.env.example`.

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_SUPABASE_URL=https://xxxxx.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=eyJhbGc...
```

> Em produção, as variáveis tanto do frontend quanto do backend devem ficar centralizadas no arquivo `.env` (ou outro método de injeção direto de envs) na raiz do servidor, já que o build ocorre localmente na Hostinger.

> **`SUPABASE_DB_URL` é obrigatória.** Sem ela o backend não sobe: memória das conversas, documentos e mídias moram no Postgres.

---

## Desenvolvimento Local

Pré-requisitos: `uv` (Python 3.12), Node.js 22 e pnpm. Instale as dependências uma vez com `uv sync` em `backend/` e `pnpm install` em `frontend/`.

### Mac/Linux

```bash
./start.sh   # backend (8000) e frontend (3000) no mesmo terminal; Ctrl+C encerra
./stop.sh    # libera as portas se algum processo ficar preso
```

O `start.sh`:
1. Confere `uv`, `pnpm` e `node` (põe o Node 22 do Homebrew no PATH se preciso)
2. Verifica `backend/.env` (copia da raiz se necessário) e avisa se faltar `frontend/.env.local`
3. Encerra instâncias anteriores com `stop.sh`
4. Sobe `uv run main.py` e `pnpm dev`, com a saída prefixada por `[api]` e `[web]`

> Se o frontend travar em "Compiling", apague `frontend/.next` (cache do Next.js).

### Windows

```bat
start.bat
stop.bat
```

O `start.bat`:
1. Verifica a existência do `.env` (copia da raiz para `backend/` se necessário)
2. Abre Backend API em janela `cmd` separada via `uv run main.py`
3. Abre Frontend em janela `cmd` separada

### Portas

| Serviço | Porta |
|---------|-------|
| Backend (FastAPI + LangGraph) | 8000 |
| Frontend (Next.js) | 3000 |

### Backend sozinho

```bash
cd backend
uv run main.py                         # API em http://127.0.0.1:8000
uv run python -m scripts.conversar     # chat de terminal (outra aba); pede e-mail e senha da sua conta
```

### Migração dos dados da versão Agno (já executada)

Para levar as transcrições antigas (`backend/transcricoes.json`) para o banco, como dados da sua conta (pode repetir sem duplicar):

```bash
uv run python -m scripts.migracoes.importar_transcricoes --email voce@exemplo.com
```

Os PDFs indexados pelo Agno já foram copiados para as tabelas novas, e as tabelas antigas (schema `ai`) foram apagadas.

**LangSmith (opcional):** para ver o passo a passo de cada execução no painel da LangChain, preencha `LANGSMITH_TRACING=true` e `LANGSMITH_API_KEY` no `backend/.env`. Isso envia o conteúdo das conversas para o serviço da LangChain; deixe desligado se não quiser.

---

## CI/CD — GitHub Actions

Fluxo automático em todo push para `main`:

```text
Push para main
    ↓
GitHub Actions
    ├── Linting (ruff, eslint)
    ├── Segurança (bandit, audit)
    └── Testes (pytest)
```

Neste modelo simplificado, as imagens Docker não são enviadas para um Registry externo. Em vez disso, a própria VPS da Hostinger faz o pull do novo código e builda as imagens localmente. 

As variáveis do frontend (`NEXT_PUBLIC_*`) não precisam mais ser cadastradas como secrets no GitHub, elas são injetadas diretamente durante o build local na VPS usando o arquivo `.env`.

---

## Produção (Hostinger VPS)

### Pré-requisitos

```bash
# Docker e Docker Compose instalados
docker --version
docker compose version

# Rede nginx-proxy (se usar Nginx Proxy Manager)
docker network create nginx-proxy
```

### Novo Servidor (Deploy Inicial)

```bash
git clone https://github.com/alemigliorin/multiagentes.git
cd multiagentes

# Criar .env com as variáveis de backend e frontend
cp .env.example .env
nano .env  # Preencher as chaves

chmod +x scripts/deploy.sh
./scripts/deploy.sh
```

### Atualizar após novo código (Push para main)

Acesse a VPS na pasta do projeto e rode:

```bash
./scripts/deploy.sh
```

O script:
1. Confere se o `.env` tem as variáveis obrigatórias preenchidas, sem mostrar os valores
2. Deixa o código igual ao da `main` no GitHub (`git fetch` e `git reset --hard`, não `git pull`, porque o histórico já foi reescrito uma vez). Recusa se houver alteração local em arquivo versionado
3. Builda as imagens na própria VPS e reinicia os containers, removendo os de serviços que não existem mais
4. Apaga imagens sem uso e mostra os containers no ar

### Migração da versão Agno (uma vez)

O clone antigo da VPS ainda tem o `deploy.sh` velho, que usa `git pull` e falha com o histórico novo. Na primeira vez, atualize o código à mão e depois rode o script novo:

```bash
cd ~/multiagentes
git status                  # confira que não há alteração local que você queira guardar
git fetch origin
git reset --hard origin/main
./scripts/deploy.sh
```

No `.env` da VPS, compare com o `.env.example`:
- Podem sair: `GROQ_API_KEY`, `DEEPSEEK_API_KEY`, `OS_SECURITY_KEY` e `SKIP_PDF_LOAD`. Se ficarem, são ignoradas.
- `SUPABASE_DB_URL` precisa apontar para o Session pooler (`aws-1-...pooler.supabase.com:5432`), não para `db.<ref>.supabase.co`.
- `CORS_ORIGINS` precisa incluir `https://multiagentes.migliorinlabs.cloud`.

Depois, confira:
- `https://api.migliorinlabs.cloud/health` responde `{"status":"ok"}`
- `https://api.migliorinlabs.cloud/agents` dá 404 (rota do Agno, que não existe mais)
- O login em `https://multiagentes.migliorinlabs.cloud` funciona e uma conversa responde

### Recriar Ambiente do Zero (Hard Reset)

Se o build continuar utilizando cache antigo e as alterações não refletirem em produção, force uma recriação limpa:

1. Acesse a pasta do projeto:
   ```bash
   cd ~/multiagentes
   ```
2. Derrube todos os containers e apague as redes/volumes locais:
   ```bash
   docker compose -f docker-compose.prod.yml down -v
   ```
3. Garanta que seu código local é idêntico ao remoto (destrói modificações locais não commitadas):
   ```bash
   git fetch origin
   git reset --hard origin/main
   ```
4. Recrie a rede externa (se necessário):
   ```bash
   docker network create nginx-proxy || true
   ```
5. Rebuilde as imagens forçando a não utilizar nenhum cache anterior (pode demorar):
   ```bash
   docker compose -f docker-compose.prod.yml build --no-cache
   ```
6. Suba a aplicação recriada:
   ```bash
   ./scripts/deploy.sh
   ```
---

## Verificação Pré-push

Simula o build do GitHub Actions localmente antes de fazer push:

```powershell
.\scripts\verify-build.bat
```

---

## Troubleshooting

### "URL and Key are required" (Supabase)

O Next.js foi compilado sem as variáveis de ambiente.

**Causa:** Secrets não configurados no GitHub Actions ou cache de imagem antiga.

**Solução — rebuild sem cache na VPS:**
```bash
docker compose -f docker-compose.prod.yml build --no-cache frontend
docker compose -f docker-compose.prod.yml up -d frontend
```

**Verificar variáveis no container:**
```bash
docker exec -it multiagentes-frontend-1 env | grep SUPABASE
docker exec -it multiagentes-backend-1 env | grep SUPABASE
```

### Backend não sobe: erro de conexão com o Postgres

**Causa:** `SUPABASE_DB_URL` ausente ou apontando para a conexão direta (só IPv6). Use o Session pooler.

**Diagnóstico:**
```bash
# Deve imprimir a URL do banco
docker exec -it multiagentes-backend-1 printenv SUPABASE_DB_URL
```

**Solução:** Adicionar ao `.env` da VPS (na raiz do projeto):
```env
SUPABASE_DB_URL=postgresql://postgres.PROJECT_REF:SENHA@aws-1-us-east-1.pooler.supabase.com:5432/postgres
```
Depois reiniciar o container:
```bash
docker compose -f docker-compose.prod.yml up -d backend
```

### "Invalid Refresh Token: Refresh Token Not Found" (Frontend SSR)

**Causa:** O middleware do Next.js (`src/middleware.ts`) não existia — estava nomeado incorretamente como `src/proxy.ts`. Sem o middleware, a sessão do Supabase jamais era renovada pelo servidor.

**Verificação:** O arquivo `src/middleware.ts` deve existir e exportar a função `middleware` (não `proxy`). Este arquivo foi corrigido no código — basta fazer deploy.

### Backend não inicia

```bash
# Ver logs
docker compose -f docker-compose.prod.yml logs backend --tail=50

# Verificar variáveis
docker exec -it multiagentes-backend-1 env | grep OPENAI
```

### Health check falha

```bash
curl https://api.migliorinlabs.cloud/health
# Deve retornar: {"status": "ok"}
```

### Frontend mostra "Sessão expirada" ou "Não foi possível falar com o servidor"

- Sessão expirada: saia e entre de novo.
- Servidor: confira `NEXT_PUBLIC_API_URL` (no build) e se a origem do frontend está em `CORS_ORIGINS`.

---

## Arquivos de Configuração Docker

| Arquivo | Uso |
|---------|-----|
| `docker-compose.yml` | Desenvolvimento local (build local, reload) |
| `docker-compose.prod.yml` | Produção (Build source via Docker, restart: unless-stopped) |
| `frontend/Dockerfile` | Multi-stage build do Next.js |
| `backend/Dockerfile` | Build do FastAPI com uv |
| `.github/workflows/` | Pipelines de CI/CD |
