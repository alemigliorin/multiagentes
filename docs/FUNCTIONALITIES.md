# Funcionalidades

## Agentes Especializados

O sistema possui 6 agentes especializados coordenados por um orquestrador central. Todos são carregados sob demanda (lazy-loading).

### Orquestrador

- **Modelo:** OpenAI gpt-5.4-mini (`ORCHESTRATOR_MODEL_ID`; trocável pela tela via `/api/config/model`)
- **Responsabilidade:** Recebe a mensagem do usuário, analisa a intenção e decide quais agentes acionar. Consolida as respostas antes de retornar ao frontend. É o agente padrão do sistema.
- **Instruções:** `backend/prompts/orquestrador.md`

### Pesquisador

- **Modelo:** OpenAI gpt-5.4-nano (`DEFAULT_MODEL_ID`)
- **Ferramentas:** `busca_rapida`, `busca_profunda` (Tavily API)
- **Responsabilidade:** Pesquisa web em tempo real. Usado quando a resposta requer dados atualizados que não estão no conhecimento do modelo.
- **Instruções:** `backend/prompts/pesquisador.md`

### Copywriter

- **Modelo:** OpenAI gpt-5.4-nano (`DEFAULT_MODEL_ID`)
- **Ferramentas:** `get_creator_transcripts`, `list_available_creators`
- **Responsabilidade:** Criação de conteúdo persuasivo, copies e textos de marketing baseados no estilo de criadores de referência.
- **Instruções:** `backend/prompts/copywriter.md`

### Jurídico

- **Modelo:** OpenAI gpt-5.4-nano (`DEFAULT_MODEL_ID`)
- **Ferramentas:** Nenhuma
- **Responsabilidade:** Análise de compliance, revisão de termos, avaliação de riscos legais e interpretação de legislação.
- **Instruções:** `backend/prompts/juridico.md`

### Criador de Experts

- **Modelo:** OpenAI gpt-5.4-nano (`DEFAULT_MODEL_ID`)
- **Ferramentas:** Nenhuma
- **Responsabilidade:** Criação de personas, big ideas, estratégias de posicionamento e frameworks de conteúdo.
- **Instruções:** `backend/prompts/criador_experts.md`

### Criador de Mídia

- **Modelo:** Google Gemini 2.5-flash (`CRIADOR_MIDIA_MODEL_ID`)
- **Ferramentas:** `gerar_imagem`, `gerar_video`, `consultar_status_video`
- **Responsabilidade:** Geração de imagens e vídeos via Google Generative AI.
- **Instruções:** `backend/prompts/criador_midia.md`

### Agente PDF

- **Modelo:** OpenAI gpt-5.4-nano (`DEFAULT_MODEL_ID`)
- **Ferramentas:** Knowledge base PgVector (RAG)
- **Responsabilidade:** Análise e resposta a perguntas sobre documentos PDF previamente carregados.
- **Instruções:** `backend/prompts/agente_pdf.md`

---

## Endpoints da API

### Health Check

```
GET  /health
HEAD /health
```

Retorna `{"status": "ok"}`. Usado para probes de infraestrutura.

### Arquivos Estáticos (Mídia) / Supabase Storage

Arquivos gerados pelos agentes (como o Criador de Mídia) são salvos diretamente no **Supabase Storage** no bucket público `media`.
- Nenhuma imagem ou vídeo longo é salvo no disco do servidor.
- `GET /media/list` -> Lista todos os arquivos (imagens e vídeos) presentes no bucket `media` usando a API do Supabase e retorna metadata.
- As URLs retornadas para download/preview são nativas da CDN do Supabase (absolutas e públicas).

### Endpoints da Agno (AgentOS)

O core do sistema usa o framework Agno, que expõe os endpoints de execução dos agentes.

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| `GET`  | `/agents` | Lista os agentes disponíveis e seus metadados. |
| `POST` | `/agents/{agent_id}/runs` | Executa um agente. Resposta em SSE. |
| `GET`  | `/sessions` | Lista as sessões de chat. |
| `GET`  | `/sessions/{session_id}/runs` | Obtém o histórico de mensagens de uma sessão. |
| `DELETE` | `/sessions/{session_id}` | Remove uma sessão. |

Headers obrigatórios para estas rotas:
```
Authorization: Bearer <supabase_access_token>
Content-Type: application/json
```

### Upload de PDF

```
POST /upload-pdf
```

Parâmetros (multipart/form-data):

| Campo | Tipo | Obrigatório | Descrição |
|-------|------|-------------|-----------|
| `file` | arquivo | Sim | PDF a ser processado |
| `save_to_rag` | boolean | Não | Indexar no PgVector (padrão: false) |

Validações aplicadas:
- MIME type deve ser `application/pdf`
- Nome do arquivo é substituído por UUID (proteção contra path traversal)

### Upload de Vídeo

```
POST /upload-video
```

Parâmetros (multipart/form-data):

| Campo | Tipo | Obrigatório | Descrição |
|-------|------|-------------|-----------|
| `file` | arquivo | Sim | Arquivo de vídeo |
| `creator` | string | Sim | Nome do criador (organiza o armazenamento) |

O nome do criador é sanitizado antes de ser usado como nome de diretório.
### Gerenciamento de Sessões

As sessões são armazenadas na tabela `ai.sessions` e as aprovações de ferramentas em `ai.agno_approvals`.

**Estrutura Importante:**
- `ai.sessions.title`: Título da sessão (adicionado para compatibilidade com Agno v2.5).
- `ai.agno_approvals.run_status`: Status de execução da aprovação.

---

### API v2 (LangGraph) — protótipo

Roda em `http://127.0.0.1:8001` (`uv run servidor_v2.py`). Especialistas ligados ao orquestrador: **Pesquisador**, **Copywriter** (base de roteiros de criadores, tabela `langgraph.transcricoes`), **Jurídico**, **Criador de Experts**, **Agente de PDF** (busca por significado nos documentos do usuário) e **Criador de Mídia** (imagens com Imagen 4 e vídeos com Veo 3.1; sem `GOOGLE_API_KEY` ele avisa que a geração está indisponível).

Todas as rotas, menos `/health`, exigem `Authorization: Bearer <access_token do Supabase>`. Sem token ou com token inválido/expirado → `401`. Cada usuário só vê e apaga as próprias conversas (conversa de outro → `404`).

**Limites por usuário:** uma resposta em andamento por vez e até 30 mensagens por minuto; acima disso → `429`. CORS liberado só para as origens de `CORS_ORIGINS`.

**`POST /v2/chat`** — envia uma mensagem e recebe a resposta em streaming (Server-Sent Events).

```json
{"mensagem": "Qual a cotação do dólar?", "conversa_id": "opcional", "modelo": "opcional, ex: claude-sonnet-5-5"}
```

Sem `conversa_id`, uma conversa nova é criada; o id aceita só letras, números, `-` e `_` (até 100). Sem `modelo`, usa `ORCHESTRATOR_MODEL_ID`. Modelo fora da lista → `400`; mensagem vazia ou id inválido → `422`.

Eventos, na ordem em que podem chegar:

| Evento | Dados | Quando |
|---|---|---|
| `inicio` | `conversa_id`, `modelo` | Sempre o primeiro |
| `delegacao_inicio` | `agente`, `tarefa` | O orquestrador acionou um especialista |
| `delegacao_fim` | `agente` | O especialista terminou |
| `texto` | `conteudo` | Pedaço da resposta do orquestrador |
| `erro` | `mensagem` | Falha durante a execução (encerra o stream) |
| `fim` | `conversa_id` | Resposta completa |

**`GET /v2/conversas`** — as conversas do usuário (`conversa_id`, `titulo`, `criada_em`, `atualizada_em`), da mais recente para a mais antiga, até 200. O título é o começo da primeira mensagem.

**`GET /v2/conversas/{conversa_id}`** — histórico (`papel`: `usuario`/`assistente`, `conteudo`). `404` se a conversa não existe ou é de outro usuário.

**`DELETE /v2/conversas/{conversa_id}`** — apaga a conversa e a memória dela. `204`, ou `404` se não existe ou é de outro usuário.

**`GET /v2/modelos`** — modelo padrão e lista de modelos aceitos.

**Documentos (PDF)** — até 20 MB por arquivo (`413` acima disso; `400` se não for PDF; `422` se o PDF não tiver texto extraível, como um digitalizado):
- **`POST /v2/documentos`** (multipart, campo `arquivo`) — indexa o PDF na base do usuário: texto por página, trechos de até 1.500 caracteres com 200 de sobreposição, embeddings `text-embedding-3-small`. Resposta `201` com `documento_id`, `nome`, `paginas`, `trechos`.
- **`POST /v2/documentos/extrair`** — só extrai o texto (até 90 mil caracteres, `truncado` indica corte), para anexar a uma mensagem. Mensagens aceitam até 100 mil caracteres.
- **`GET /v2/documentos`** — documentos do usuário. **`DELETE /v2/documentos/{id}`** — apaga o documento e seus trechos (`404` se for de outro usuário).

**Mídia** — arquivos no bucket privado `midia` do Supabase Storage, em `<usuario_id>/...`; a política do bucket só deixa cada usuário acessar a própria pasta, e o backend usa o token do próprio usuário (não há chave de serviço). Vídeos são gerados em segundo plano pelo Google: o Criador de Mídia devolve um ID e consulta depois com `consultar_status_video`.
- **`GET /v2/midia`** — imagens e vídeos do usuário (`estado`: pronta, processando ou falhou), com links assinados válidos por 7 dias.

**Transcrições de criadores** (base de roteiros do Copywriter):
- **`POST /v2/transcricoes`** (multipart: `criador` e `arquivo`) — transcreve um vídeo ou áudio (mp3, mp4, m4a, wav, webm, ogg, mpeg; até 25 MB, limite da OpenAI) e guarda só o texto. O arquivo é descartado.
- **`GET /v2/transcricoes`** — criadores e quantidade de roteiros de cada um.

**`GET /health`** — `{"status": "ok"}` (público).

## Base de Conhecimento (RAG)

O sistema utiliza PgVector (extensão do PostgreSQL) para armazenar e buscar embeddings de documentos PDF.

**Fluxo de indexação:**
1. Upload via `POST /upload-pdf` com `save_to_rag=true`
2. Texto extraído com pypdf
3. Gerado embedding via OpenAI
4. Vetor armazenado no PgVector (Supabase)

**Fluxo de consulta:**
1. Pergunta do usuário enviada para o Agente PDF
2. Embedding da pergunta gerado
3. Busca por similaridade no PgVector
4. Contexto relevante injetado no prompt do agente

---

## Ferramentas de Busca Web

Duas ferramentas com profundidades diferentes, ambas via Tavily API (com sistema de tolerância a falhas via DuckDuckGo):

| Ferramenta | Latência Normal (Timeout Limite) | Uso |
|-----------|----------|-----|
| `busca_rapida` | ~2s (10s) | Perguntas factuais simples |
| `busca_profunda` | ~8s (20s) | Pesquisa com múltiplas fontes e análise |

Se `TAVILY_API_KEY` não estiver definida, ou se a API oficial cair / demorar mais que o Timeout definido em `.env` (`TAVILY_TIMEOUT_RAPIDA` ou `TAVILY_TIMEOUT_PROFUNDA`), as ferramentas usarão a biblioteca local `duckduckgo-search` de forma inteiramente invisível, preservando a experiência dos Agentes sem impactá-los com erros catastróficos.

---

## Geração de Mídia

O Criador de Mídia usa Google Generative AI para:

- **Imagens:** Geradas sincronamente via `gerar_imagem`
- **Vídeos:** Gerados assincronamente via `gerar_video`; o status é consultado via `consultar_status_video`

O processamento de vídeo local (cortes, transcrição) usa FFmpeg via `ffmpeg-python`.

---

## Autenticação

Autenticação baseada em Supabase Auth (JWT tokens).

**Fluxo:**
1. Usuário faz login no frontend (email/senha ou OAuth)
2. Supabase retorna `access_token` JWT
3. Frontend inclui o token no header `Authorization: Bearer <token>`
4. Middleware do backend valida o token via SDK do Supabase

> **Atenção:** No backend Agno (porta 8000) a validação de token está desativada no middleware (`auth_logging.py`). Ele será desligado na migração e não deve voltar à produção. O backend v2 valida o token em todas as rotas (veja "API v2").

**Cadastro fechado:** a tela de login não oferece mais cadastro, e o cadastro público deve ficar desligado no Supabase (Authentication → Sign In / Providers → "Allow new users to sign up"). Novos acessos são criados por convite no painel do Supabase (Authentication → Users → Invite user).

---

## Estado do Frontend

O estado global do chat é gerenciado com **Zustand** e persiste em `localStorage`.

Estrutura do estado:
- Lista de conversas (histórico)
- Conversa ativa
- Mensagens da conversa atual
- Estado de carregamento (streaming ativo)

O componente `ChatArea` consome o estado via hooks do Zustand e renderiza mensagens em Markdown usando `react-markdown`.
