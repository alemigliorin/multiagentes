# Deploy

## Ambientes

| Ambiente | Arquivo | Imagens |
|----------|---------|---------|
| Desenvolvimento | `docker-compose.yml` | Buildadas localmente com `--reload` |
| Produção | `docker-compose.prod.yml` | Montadas pelo GitHub Actions e publicadas no GHCR; a VPS só baixa |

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

# Portal de viagens (opcionais; os padrões servem para produção)
VIAGENS_ORIGEM=https://viagens.migliorinlabs.cloud   # somada às CORS_ORIGINS
VIAGENS_MODEL_ID=gpt-5.4-mini                        # Planejador de Viagens
VIAGENS_LIMITE_DIARIO=20                             # análises por usuário a cada 24 h

# LangSmith (opcional): envia o conteúdo das conversas para o painel da LangChain
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
```

### Supabase

Na primeira subida, o backend cria sozinho (de forma idempotente): o schema `langgraph`, as tabelas do checkpointer e as do sistema, o RLS de todas elas e o bucket privado `midia` com a política "cada usuário na própria pasta". Não há passo manual no painel, exceto:

- **Authentication → Sign In / Providers → Allow new users to sign up: desligado.** O acesso é só por convite (Authentication → Users → Invite).
- **Permissão por app.** As contas do Supabase são compartilhadas com outros apps (como o portal de viagens). Para uma conta usar o Multiagentes, ela precisa de `multiagentes` em `app_metadata.apps`. No SQL Editor:

  ```sql
  update auth.users
  set raw_app_meta_data = raw_app_meta_data || '{"apps": ["multiagentes"]}'::jsonb
  where email = 'pessoa@exemplo.com';
  ```

  Isso substitui a lista: para manter outros apps, liste todos (por exemplo `["multiagentes", "viagens"]`). Vale no próximo token da pessoa (até 1 hora, ou ao entrar de novo).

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

## Deploy contínuo — GitHub Actions

Todo push na `main` publica em produção (`.github/workflows/deploy.yml`):

```text
merge na main
  ├── CI do backend (ruff, bandit, pip-audit, pytest) ─┐
  └── CI do frontend (lint, tipos, build, audit, E2E) ─┤ se algum falhar, para aqui
                                                       ↓
  imagens do backend, do frontend e do portal de viagens publicadas no GHCR, marcadas com o commit
                                                       ↓
  espera a aprovação no ambiente "produção" (um clique no GitHub)
                                                       ↓
  SSH na VPS: scripts/deploy.sh <commit> baixa as imagens e sobe os containers
                                                       ↓
  confere que /health responde com a versão nova, que o site abre
  e (se VIAGENS_URL estiver definida) que o portal de viagens responde com a versão nova
```

- **Na VPS não há build:** ela só baixa as imagens prontas. O código vem nas imagens; da VPS só são usados o `docker-compose.prod.yml`, o `scripts/deploy.sh` e o `.env`.
- **Voltar uma versão:** Actions → Deploy → Run workflow, com o commit completo (40 caracteres) de uma versão já publicada. Pula testes e build e sobe aquela versão. Só funciona para versões a partir da que trouxe o portal de viagens, porque as anteriores não têm a imagem dele.
- **Em PRs** que mexem em Dockerfile, compose ou no próprio deploy, o workflow monta as imagens sem publicar, para pegar erro de build antes do merge.
- **A versão no ar** aparece em `/health`: `{"status": "ok", "versao": "<commit>"}`.
- **A chave SSH do GitHub só roda o deploy:** no `authorized_keys` da VPS ela tem `command="…/scripts/deploy.sh"`, então qualquer comando enviado vira só o argumento do script, e o script aceita apenas um commit de 40 caracteres.

### O que fica onde

| Onde | O quê |
|------|-------|
| GitHub, ambiente `produção` (Settings → Environments) | Secrets `VPS_HOST` (IP da VPS) e `VPS_SSH_KEY` (chave privada do deploy); revisor obrigatório: você |
| GitHub, variáveis do repositório (Settings → Secrets and variables → Actions → Variables) | `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (públicos: vão para o navegador do frontend e do portal de viagens), `VPS_HOST_KEY` (chave pública do servidor SSH). Opcionais: `VPS_USER` (padrão `root`), `VPS_SSH_PORT` (padrão 22) e `VIAGENS_URL` (`https://viagens.migliorinlabs.cloud`, para o deploy conferir o portal) |
| VPS, `.env` na raiz do clone | Chaves das APIs e `SUPABASE_DB_URL` (modelo em `.env.example`). Nunca sai da VPS |
| GHCR (Packages do GitHub) | Imagens `multiagentes-backend`, `multiagentes-frontend` e `multiagentes-viagens`, públicas (não contêm segredos) |

---

## Produção (Hostinger VPS)

### Configuração inicial (uma vez)

**1. Na VPS**, entre na pasta do clone, atualize-o e crie a chave que o GitHub vai usar. Para achar a pasta: `docker ps --format '{{.Names}}  {{.Label "com.docker.compose.project.working_dir"}}'`.

```bash
cd <pasta do clone>
git status                       # confira que não há alteração local que você queira guardar
git fetch origin && git reset --hard origin/main
ssh-keygen -t ed25519 -N "" -C github-deploy -f ~/.ssh/github_deploy
echo "command=\"$(pwd)/scripts/deploy.sh\",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty $(cat ~/.ssh/github_deploy.pub)" >> ~/.ssh/authorized_keys
base64 -w0 ~/.ssh/github_deploy; echo   # chave privada numa linha só: vai para o secret VPS_SSH_KEY
cat /etc/ssh/ssh_host_ed25519_key.pub   # chave do servidor: vai para a variável VPS_HOST_KEY
```

Depois de copiar a chave privada para o GitHub, apague-a da VPS: `rm ~/.ssh/github_deploy`.

No `.env` da VPS, compare com o `.env.example`:
- Podem sair: `NEXT_PUBLIC_API_URL`, `GROQ_API_KEY`, `DEEPSEEK_API_KEY`, `OS_SECURITY_KEY` e `SKIP_PDF_LOAD`.
- `SUPABASE_DB_URL` precisa apontar para o Session pooler (`aws-1-...pooler.supabase.com:5432`), não para `db.<ref>.supabase.co`.
- `CORS_ORIGINS` precisa incluir `https://multiagentes.migliorinlabs.cloud`.

**2. No GitHub:**
- Settings → Environments → New environment `produção`:
  - Required reviewers: você.
  - Deployment branches: `main`.
  - Environment secrets: `VPS_HOST` e `VPS_SSH_KEY`.
- Settings → Secrets and variables → Actions → Variables: `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` e `VPS_HOST_KEY`.

**3. Primeiro deploy:** Actions → Deploy → Run workflow (sem versão). Quando ele parar esperando aprovação, as imagens já estarão no GHCR. Antes de aprovar, torne as duas públicas, para a VPS baixar sem login: no seu perfil do GitHub → Packages → `multiagentes-backend` → Package settings → Change visibility → Public. Repita para `multiagentes-frontend`. Depois aprove o deploy.

**4. Confira:**
- `https://api.migliorinlabs.cloud/health` mostra a versão.
- `https://api.migliorinlabs.cloud/agents` dá 404, porque é a rota do Agno, que não existe mais.
- O login em `https://multiagentes.migliorinlabs.cloud` funciona e uma conversa responde.

### Portal de viagens (uma vez)

O portal sobe junto com o resto, no container `multiagentes-viagens-1` (porta 80, rede `nginx-proxy`). Para ele ter endereço:

1. **DNS** (Hostinger → Domínios → `migliorinlabs.cloud` → DNS): registro `A`, nome `viagens`, apontando para o IP da VPS.
2. **Nginx Proxy Manager** → Proxy Hosts → Add: domínio `viagens.migliorinlabs.cloud`, esquema `http`, host `multiagentes-viagens-1`, porta `80`; na aba SSL, peça o certificado do Let's Encrypt e marque Force SSL e HTTP/2.
3. **GitHub:** a imagem `multiagentes-viagens` nasce privada: torne-a pública como as outras (passo 3 acima) antes de aprovar o primeiro deploy que a inclui. Depois, crie a variável `VIAGENS_URL` = `https://viagens.migliorinlabs.cloud`.
4. **Supabase:** o schema `viagens` precisa estar em Project Settings → Data API → Exposed schemas (só ele; o `langgraph` não deve ser exposto).

### Novo servidor

Docker com Compose, a rede `docker network create nginx-proxy`, `git clone https://github.com/alemigliorin/multiagentes.git` (em qualquer pasta), o `.env` a partir do `.env.example` e a configuração inicial acima.

### Deploy à mão (sem o GitHub)

Na VPS, com o commit completo de uma versão cujas imagens já estão no GHCR:

```bash
cd <pasta do clone> && ./scripts/deploy.sh <commit>
```

O script:
1. Confere se o `.env` tem as variáveis obrigatórias preenchidas, sem mostrar os valores
2. Deixa compose e script iguais aos da `main` (`git fetch` e `git reset --hard`, não `git pull`, porque o histórico já foi reescrito uma vez). Recusa se houver alteração local em arquivo versionado
3. Baixa as imagens daquela versão e sobe os containers, esperando os healthchecks dos dois
4. Apaga imagens sem uso e mostra os containers no ar

---

## Verificação Pré-push

Os mesmos passos do CI, localmente:

```bash
cd backend && uv run ruff format --check . && uv run ruff check . && uv run pytest
cd frontend && pnpm run validate && pnpm run build
```

As imagens Docker são montadas pelo GitHub nos PRs que mexem nelas; não é preciso Docker no Mac.

---

## Troubleshooting

### "URL and Key are required" (Supabase)

O frontend foi montado sem as variáveis `NEXT_PUBLIC_SUPABASE_*`, que entram na imagem durante o build no GitHub Actions.

**Solução:** confira as variáveis do repositório (Settings → Secrets and variables → Actions → Variables) e rode o deploy de novo (Actions → Deploy → Run workflow). O build falha cedo, com aviso, se alguma estiver faltando.

**Verificar variáveis do backend no container:**
```bash
docker exec multiagentes-backend-1 env | grep -c SUPABASE   # conta as variáveis, sem mostrar valores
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

### Deploy falha com "error from registry: denied"

As imagens são públicas no GHCR, mas um login antigo salvo no Docker da VPS faz o registro negar até imagem pública. Na VPS:

```bash
grep -o '"ghcr.io"' ~/.docker/config.json   # se aparecer, há login salvo
docker logout ghcr.io
```

### Deploy falha com "Load key ...: error in libcrypto"

O secret `VPS_SSH_KEY` chegou corrompido (copiar uma chave de várias linhas pelo terminal do navegador costuma quebrar o texto). Gere a chave de novo e cole a saída de `base64 -w0 ~/.ssh/github_deploy`, que é uma linha só.

### Deploy falha com "ssh: connect to host ... port 22: Connection timed out"

O runner do GitHub não conseguiu abrir a conexão com a VPS. O passo já tenta 3 vezes, com 30 s entre elas, e só repete quando o próprio `ssh` falha (repetir o `deploy.sh` com a mesma versão é seguro). Se as 3 falharem, use **Re-run failed jobs** no run (as imagens não são montadas de novo; a aprovação é pedida outra vez). Se continuar, confira no painel da Hostinger o firewall da VPS e se alguma proteção contra força bruta está barrando os IPs do GitHub.

### Health check falha

```bash
curl https://api.migliorinlabs.cloud/health
# Deve retornar: {"status": "ok", "versao": "<commit no ar>"}
```

### Frontend mostra "Sessão expirada" ou "Não foi possível falar com o servidor"

- Sessão expirada: saia e entre de novo.
- Servidor: confira `NEXT_PUBLIC_API_URL` (no build) e se a origem do frontend está em `CORS_ORIGINS`.

---

## Arquivos de Configuração Docker

| Arquivo | Uso |
|---------|-----|
| `docker-compose.yml` | Desenvolvimento local (build local, reload) |
| `docker-compose.prod.yml` | Produção: imagens do GHCR na versão `VERSAO`, com healthchecks |
| `frontend/Dockerfile` | Multi-stage build do Next.js |
| `backend/Dockerfile` | Build do FastAPI com uv |
| `viagens/Dockerfile`, `viagens/nginx.conf` | Portal de viagens: site estático no nginx, com cabeçalhos de segurança |
| `.github/workflows/` | CI (backend e frontend) e deploy contínuo (`deploy.yml`) |
| `scripts/deploy.sh` | Roda na VPS: baixa e sobe uma versão |
