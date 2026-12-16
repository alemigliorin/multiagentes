# Arquitetura do Sistema

## Visão Macro

O Multiagentes é uma plataforma baseada em orquestração de agentes de IA. Um agente orquestrador central recebe as requisições do usuário e delega tarefas para agentes especializados, cada um com ferramentas e modelos de LLM próprios.

```
┌────────────────────────────────────────────────┐
│                   FRONTEND                     │
│              Next.js (:3000)                   │
└────────────────────────────────────────────────┘
                        │ HTTP / SSE
                        ▼
┌────────────────────────────────────────────────┐
│              GATEWAY HTTP (FastAPI)            │
│  CORSMiddleware · Auth Middleware · Routers    │
└────────────────────────────────────────────────┘
                        │
                        ▼
┌────────────────────────────────────────────────┐
│           ORQUESTRADOR (gpt-4o-mini)           │
│    Analisa a intenção e delega para agentes    │
└────────────────────────────────────────────────┘
        │         │        │        │        │
        ▼         ▼        ▼        ▼        ▼
┌──────────┐ ┌────────┐ ┌──────┐ ┌──────┐ ┌────────────┐
│Pesquisa- │ │Copy-   │ │Jurí- │ │Cria- │ │  Criador   │
│  dor     │ │writer  │ │dico  │ │ dor  │ │  de Mídia  │
│(gpt-4o)  │ │(gpt-4o)│ │(gpt- │ │Exper │ │  (Gemini   │
│          │ │        │ │ 4o)  │ │  ts  │ │  2.5-flash)│
└──────────┘ └────────┘ └──────┘ └──────┘ └────────────┘
      │                                           │
      ▼                                           ▼
┌──────────┐                             ┌────────────────┐
│  Tavily  │                             │ Google Gen AI  │
│  Search  │                             │ (img/vídeo)    │
└──────────┘                             └────────────────┘
                        │
                        ▼
┌────────────────────────────────────────────────┐
│              DADOS & CONHECIMENTO              │
│  Supabase (Auth, Sessões) · PgVector (PDFs)   │
│  Uploads locais (vídeos)                      │
└────────────────────────────────────────────────┘
```

## Estrutura de Diretórios

```
multiagentes/
├── backend/
│   ├── agents/            # Lógica de agentes
│   │   ├── factory.py     # Registry de modelos LLM
│   │   ├── delegation.py  # Função _delegate() padronizada
│   │   ├── orchestrator.py# Agente orquestrador
│   │   └── specialists.py # Agentes especialistas (lazy-loaded)
│   ├── config/
│   │   ├── settings.py    # Pydantic BaseSettings
│   │   └── cors.py        # Parsing de CORS origins
│   ├── knowledge/
│   │   ├── pdf_knowledge.py # RAG com PgVector
│   │   └── tavily.py        # Singletons de busca web
│   ├── middleware/
│   │   ├── auth_logging.py  # Logging e autenticação
│   │   └── proxy_headers.py # Anti-buffering para SSE
│   ├── routers/
│   │   ├── health.py      # GET /health
│   │   └── uploads.py     # POST /upload-pdf, /upload-video
│   ├── prompts/           # Instruções dos agentes (.md)
│   ├── scripts/diagnostico/ # Verificações manuais contra serviços reais
│   └── main.py            # Ponto de entrada FastAPI
├── frontend/              # Next.js (App Router)
│   ├── src/app/           # Páginas (chat, login)
│   ├── src/components/    # ChatArea, Sidebar, UI primitivos
│   ├── src/store.ts       # Zustand (estado global)
│   └── src/api/           # Funções de chamada à API
├── docker-compose.yml         # Desenvolvimento local
├── docker-compose.prod.yml    # Produção (imagens GHCR)
├── .github/workflows/         # CI/CD GitHub Actions
├── start.sh / stop.sh         # Scripts Mac/Linux
├── start.bat / stop.bat       # Scripts Windows
└── scripts/                   # Automação (verify-build, deploy)
```

## Backend v2 (LangGraph) — em migração

O backend está migrando de Agno para LangGraph (decisão de 16/12/2026). Durante a migração os dois convivem: o backend Agno segue na porta 8000 e o v2 roda em paralelo na porta 8001, só em `127.0.0.1`. Todas as rotas do v2, menos `/health`, exigem o token de login do Supabase.

```
backend/
├── grafo/
│   ├── modelos.py              # MODELOS aceitos (OpenAI/Anthropic) e obter_modelo(id)
│   ├── memoria.py              # Abre o banco: checkpointer + registro de conversas (schema `langgraph`)
│   ├── prompts.py              # Lê os prompts de backend/prompts/
│   ├── contexto.py             # Contexto de cada execução (usuário, modelo)
│   ├── equipe.py               # EQUIPE: especialistas, descrições de delegação e ferramentas de cada um
│   ├── ferramentas/
│   │   ├── busca.py            # busca_rapida / busca_profunda (Tavily → DuckDuckGo)
│   │   ├── transcricoes.py     # listar_criadores / roteiros_do_criador (Copywriter)
│   │   ├── documentos.py       # listar_documentos / buscar_nos_documentos (Agente de PDF)
│   │   └── midia.py            # gerar_imagem / gerar_video / consultar_status_video (Criador de Mídia)
│   ├── midia/
│   │   ├── armazem.py          # Supabase Storage (bucket privado `midia`) com o token do usuário
│   │   ├── gerador.py          # Imagen 4 e Veo 3.1 (google-genai)
│   │   └── transcritor.py      # Transcrição de vídeos de criadores (gpt-4o-mini-transcribe)
│   ├── documentos.py           # Leitura de PDF (pypdf), divisão em trechos e embeddings (text-embedding-3-small)
│   ├── especialistas/
│   │   ├── base.py             # criar_especialista e ferramenta_de_delegacao (acionar_<nome>)
│   │   └── pesquisador.py
│   └── orquestrador.py         # Agente principal; uma ferramenta acionar_<nome> por especialista
├── dados/
│   ├── transcricoes.py         # Tabela langgraph.transcricoes (roteiros de criadores, por usuário)
│   ├── documentos.py           # Tabelas langgraph.documentos e trechos (pgvector, índice HNSW por cosseno)
│   └── midias.py               # Tabela langgraph.midias, bucket privado `midia` e sua política por pasta
├── api_v2/
│   ├── autenticacao.py         # Valida o token do Supabase (ES256, chaves públicas via JWKS)
│   ├── conversas.py            # Tabela langgraph.conversas: dono, título e datas
│   └── limites.py              # 1 resposta por vez e 30 mensagens/min por usuário
└── servidor_v2.py              # FastAPI v2: /v2/chat (SSE), /v2/conversas, /v2/modelos
```

**Como funciona:**
- Orquestrador e especialistas são agentes do LangChain 1.x (`create_agent`), compilados como grafos do LangGraph.
- Cada especialista de `grafo/equipe.py` é exposto ao orquestrador como uma ferramenta assíncrona `acionar_<nome>`. O especialista é criado uma vez e reaproveitado; não guarda memória própria, recebe só a tarefa (o orquestrador inclui nela o contexto necessário) e o mesmo `Contexto`, para que as ferramentas saibam de qual usuário são os dados.
- Para adicionar um especialista: crie `prompts/<nome>.md` e uma entrada em `EQUIPE` com rótulo, descrição de delegação e ferramentas.
- A memória da conversa é do orquestrador: o checkpointer grava o estado a cada passo, identificado pelo `thread_id` = `<id do usuário>:<conversa_id>`. Como o id do usuário vem do token, um usuário nunca alcança a memória de outro, mesmo conhecendo o `conversa_id`.
- As tabelas ficam no schema `langgraph`, separadas das do Agno (`ai`), com RLS ligado e sem políticas: só o dono das tabelas (o backend) acessa; a chave pública do navegador não.
- **Autenticação:** o Supabase deste projeto assina os tokens com chave assimétrica (ES256). O backend baixa as chaves públicas do JWKS uma vez por hora e valida localmente assinatura, validade, emissor (o projeto) e público (`authenticated`), sem chamar o Supabase a cada pedido. Um logout só invalida o token quando ele expira (até 1 hora).
- O modelo do orquestrador é escolhido por conversa: o `Contexto` da execução leva o id e o middleware `escolher_modelo` troca o modelo antes de cada chamada. Não há mais estado global de modelo.
- A ferramenta de delegação emite eventos próprios (`delegacao_inicio` / `delegacao_fim`) pelo `stream_writer`, que o servidor repassa ao cliente.

## Camadas e Responsabilidades

### Config (`config/`)

Centraliza toda configuração via Pydantic `BaseSettings`. Valores são lidos de variáveis de ambiente com validação de tipo em tempo de boot. `cors.py` faz o parsing seguro da string `CORS_ORIGINS`.

### Agentes (`agents/`)

- **`factory.py`**: Registry pattern — mapeia string de provider (`"openai"`, `"anthropic"`, `"google"`, `"groq"`, `"deepseek"`) para a classe de modelo correta. Extensível sem modificar os agentes.
- **`delegation.py`**: Função `_delegate()` padronizada que todos os agentes especializados usam para chamar o sub-agente correto.
- **`specialists.py`**: Agentes são instanciados **sob demanda** (lazy-loading), evitando timeout no boot e reduzindo uso de memória.
- **`orchestrator.py`**: Agente central que recebe a requisição e decide o roteamento.

### Conhecimento (`knowledge/`)

- **`pdf_knowledge.py`**: Integração com PgVector para RAG. Inicialização lazy para não bloquear o boot caso o banco não esteja disponível.
- **`tavily.py`**: Singletons das ferramentas de busca (`busca_rapida`, `busca_profunda`). Opcionais — se `TAVILY_API_KEY` não estiver configurada, as ferramentas não são carregadas.

### Middlewares (`middleware/`)

- **`proxy_headers.py`**: Injeta `X-Accel-Buffering: no` e outros headers para garantir que o SSE (Server-Sent Events) flua sem buffering pelo proxy reverso (Nginx).
- **`auth_logging.py`**: Loga a origin de cada requisição e valida o Bearer token via Supabase.
- **`CORSMiddleware`**: (Integrado no `main.py`) Gerencia preflight requests (OPTIONS) e libera o acesso para as origins configuradas em `CORS_ORIGINS`.

### Routers (`routers/`)

- **`health.py`**: `GET /health` retorna `{"status": "ok"}`. Suporta `HEAD` e `OPTIONS` para probes de infraestrutura.
- **`uploads.py`**: Upload seguro de PDFs (com opção de indexar no RAG) e vídeos (organizados por criador).

### Frontend (`frontend/`)

- **App Router** (Next.js 16): páginas em `src/app/`
- **Supabase SSR**: autenticação com cookies; `src/utils/supabase/proxy.ts` manda para `/login` quem não está logado
- **`src/api/v2.ts`**: cliente da API v2. Toda chamada leva `Authorization: Bearer <access_token>` da sessão do Supabase. `conversar()` lê o SSE de `POST /v2/chat` com `fetch` (o `EventSource` não envia cabeçalhos)
- **`src/hooks/useConversa.ts`**: enviar mensagem (aplica os eventos `texto`, `delegacao_inicio/fim`, `erro`, `fim` na resposta em andamento), abrir, criar e listar conversas. A conversa aberta fica na URL (`?conversa=<id>`)
- **Zustand** (`store.ts`): mensagens, lista de conversas e, persistidos no `localStorage`, modelo escolhido e pastas de projeto
- O modelo escolhido na barra lateral (lista de `GET /v2/modelos`) vai em cada `POST /v2/chat`; não há configuração global no servidor

## Fluxo de uma Requisição

```
> Fluxo da API antiga (Agno). Na v2: o frontend faz `POST /v2/chat` com o token; o servidor valida o token, aplica os limites, registra a conversa e devolve SSE com os eventos do orquestrador e das delegações.

1. Usuário digita mensagem no chat (Next.js)
2. Frontend POST /agents/{agent_id}/runs com Bearer token
3. FastAPI → CORSMiddleware → auth_logging middleware
4. Router delega para o orquestrador (via Agno)
5. Orquestrador analisa a mensagem e chama _delegate() para o(s) agente(s) correto(s)
6. Agente especialista executa ferramentas (Tavily, Google AI, PgVector...)
7. Resposta gerada em streaming via SSE
8. Frontend exibe tokens em tempo real no ChatArea
```

## Providers de LLM Suportados

| Provider | Variável de Ambiente | Uso Principal |
|----------|---------------------|---------------|
| OpenAI | `OPENAI_API_KEY` | Orquestrador, maioria dos agentes |
| Google | `GOOGLE_API_KEY` | Criador de Mídia (Gemini 2.5-flash) |
| Anthropic | `ANTHROPIC_API_KEY` | Disponível via factory |
| Groq | `GROQ_API_KEY` | Disponível via factory |
| DeepSeek | `DEEPSEEK_API_KEY` | Disponível via factory |

## Decisões de Design

**Por que LangGraph em vez de Agno? (dez/2026)**
O projeto nasceu em Agno, que oferecia API simples para multi-agentes. Em 2026 o LangGraph virou o padrão de mercado (cerca de 20x mais downloads), com checkpointer oficial em Postgres, controle explícito do fluxo e documentação ampla. Como o objetivo do projeto é aprender, a migração foi feita em fases, com os dois backends convivendo até o fim.

**Por que especialistas como ferramentas, e não a biblioteca `langgraph-supervisor`?**
É o padrão recomendado na LangChain 1.x para equipes de agentes, e a biblioteca de supervisor está sem atualização desde nov/2025.

**Por que lazy-loading nos agentes?**
Cada agente especialista pode demorar para inicializar (carregar ferramentas, conectar ao banco). O lazy-loading garante boot em menos de 5 segundos mesmo com banco fora do ar.

**Por que registry pattern em `factory.py`?**
Desacopla a lógica de criação do modelo do código dos agentes. Adicionar um novo provider exige apenas uma linha no dicionário do registry.

**Por que SSE em vez de WebSocket?**
SSE é mais simples de implementar com proxies reversos (Nginx), não requer handshake bidirecional e funciona perfeitamente para o caso de uso de streaming de respostas de LLM.
