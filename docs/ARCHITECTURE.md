# Arquitetura do Sistema

## Visão Macro

```
Navegador (Next.js, porta 3000)
   │  login no Supabase Auth → access_token
   │  Authorization: Bearer <token>
   ▼
API FastAPI (backend/main.py, porta 8000)
   │  valida o token (JWKS), limites por usuário, CORS
   ▼
Orquestrador (LangGraph)
   │  delega por ferramentas acionar_<nome>
   ├── Pesquisador ........ busca_rapida / busca_profunda (Tavily → DuckDuckGo)
   ├── Copywriter ......... base de roteiros de criadores + busca
   ├── Jurídico ........... sem ferramentas
   ├── Criador de Experts . sem ferramentas
   ├── Agente de PDF ...... busca por significado nos documentos do usuário
   └── Criador de Mídia ... imagens (Imagen 4) e vídeos (Veo 3.1)
   ▼
Supabase
   ├── Postgres, schema `langgraph`: memória das conversas, conversas, transcrições,
   │   documentos e trechos (pgvector), mídias. RLS ligado, sem políticas.
   ├── Postgres, schema `viagens`: portal de viagens da família (acesso pela API do
   │   Supabase, com RLS por permissão)
   ├── Storage, bucket privado `midia`: um diretório por usuário; bucket `viagens-fotos`
   └── Auth: login por e-mail e senha, só por convite; contas compartilhadas entre os apps,
       com permissão por app em app_metadata.apps (`multiagentes`, `viagens`)
```

O portal de viagens (`viagens/`, `viagens.migliorinlabs.cloud`) é um site estático à parte: fala direto com o Supabase para os dados e só chama o backend para as análises do Planejador de Viagens (`POST /v2/viagens/{id}/analise`, permissão `viagens`) e para o roteiro em PDF (`GET /v2/viagens/{id}/roteiro.pdf`, permissão `viagens` ou `viagens-leitura`). O backend lê a viagem assumindo o papel `authenticated` com as claims do token de quem pediu, então as regras de acesso do schema `viagens` valem também para ele; e só devolve propostas, que o portal grava se a pessoa aceitar. Veja [viagens/README.md](../viagens/README.md).

## Estrutura de Diretórios

```
backend/
├── main.py                     # FastAPI: /v2/chat (SSE), conversas, documentos, mídia, transcrições
├── config/
│   ├── settings.py             # Variáveis de ambiente (pydantic-settings)
│   └── cors.py                 # parse_allowed_origins
├── api_v2/
│   ├── autenticacao.py         # Valida o token do Supabase (ES256, chaves públicas via JWKS)
│   ├── conversas.py            # Tabela langgraph.conversas: dono, título e datas
│   └── limites.py              # 1 resposta por vez e 30 mensagens/min; análises de viagem: 20 a cada 24 h
├── grafo/
│   ├── modelos.py              # MODELOS aceitos (OpenAI/Anthropic) e obter_modelo(id)
│   ├── memoria.py              # Abre o banco: checkpointer + repositórios + RLS (schema `langgraph`)
│   ├── prompts.py              # Lê os prompts de backend/prompts/
│   ├── contexto.py             # Contexto de cada execução (usuário, token, modelo)
│   ├── equipe.py               # EQUIPE: especialistas, descrições de delegação e ferramentas de cada um
│   ├── orquestrador.py         # Agente principal; uma ferramenta acionar_<nome> por especialista
│   ├── especialistas/
│   │   ├── base.py             # criar_especialista e ferramenta_de_delegacao
│   │   ├── pesquisador.py
│   │   └── planejador_viagens.py # Planejador de Viagens: análise estruturada de uma viagem do portal
│   ├── ferramentas/
│   │   ├── busca.py            # busca_rapida / busca_profunda
│   │   ├── transcricoes.py     # listar_criadores / roteiros_do_criador
│   │   ├── documentos.py       # listar_documentos / buscar_nos_documentos
│   │   └── midia.py            # gerar_imagem / gerar_video / consultar_status_video
│   ├── documentos.py           # Leitura de PDF (pypdf), trechos e embeddings (text-embedding-3-small)
│   └── midia/
│       ├── armazem.py          # Supabase Storage com o token do usuário
│       ├── gerador.py          # Imagen 4 e Veo 3.1 (google-genai)
│       └── transcritor.py      # Transcrição de vídeos (gpt-4o-mini-transcribe)
├── dados/
│   ├── transcricoes.py         # Tabela langgraph.transcricoes
│   ├── documentos.py           # Tabelas langgraph.documentos e trechos (índice HNSW por cosseno)
│   ├── midias.py               # Tabela langgraph.midias, bucket `midia` e sua política
│   └── viagens.py              # Lê uma viagem do schema `viagens` com as claims do usuário (RLS)
├── prompts/                    # Um .md por agente
├── scripts/
│   ├── conversar.py            # Chat de terminal (faz login com a sua conta)
│   └── migracoes/              # Importação das transcrições antigas (transcricoes.json)
└── tests/
    ├── api_v2/                 # Token, limites, conversas
    ├── grafo/                  # Orquestrador, equipe, documentos, mídia, Planejador de Viagens, servidor
    └── unit/                   # CORS

frontend/
├── src/app/                    # Páginas (/, /login)
├── src/api/v2.ts               # Cliente da API, com o token da sessão
├── src/hooks/useConversa.ts    # Enviar, abrir, criar e listar conversas
├── src/store.ts                # Estado (Zustand)
└── src/components/chat/        # Barra lateral e área de chat

viagens/                        # Portal de viagens (site estático, nginx)
├── index.html, app.js, estilo.css
├── sql/schema.sql              # Schema viagens, regras de acesso, bucket de fotos
├── Dockerfile, nginx.conf
└── fotos/                      # Fotos livres usadas nos roteiros
```

## Camadas e Responsabilidades

### Orquestrador e especialistas (`grafo/`)

- Orquestrador e especialistas são agentes do LangChain 1.x (`create_agent`), compilados como grafos do LangGraph.
- Cada especialista de `grafo/equipe.py` é exposto ao orquestrador como uma ferramenta assíncrona `acionar_<nome>`. O especialista é criado uma vez e reaproveitado. Não guarda memória própria: recebe só a tarefa (o orquestrador inclui nela o contexto necessário) e o mesmo `Contexto`, para as ferramentas saberem de qual usuário são os dados.
- Para adicionar um especialista: crie `prompts/<nome>.md` e uma entrada em `EQUIPE` com rótulo, descrição de delegação e ferramentas.
- As ferramentas recebem os repositórios por `Servicos` (injeção), o que permite testá-las com versões em memória.
- A ferramenta de delegação emite eventos próprios (`delegacao_inicio` / `delegacao_fim`) pelo `stream_writer`, que o servidor repassa ao cliente.
- O modelo do orquestrador é escolhido por mensagem: o `Contexto` leva o id e o middleware `escolher_modelo` troca o modelo antes de cada chamada. Os especialistas usam `DEFAULT_MODEL_ID`.

### Memória e dados (`grafo/memoria.py`, `dados/`)

- A memória da conversa é do orquestrador: o checkpointer (`AsyncPostgresSaver`) grava o estado a cada passo, identificado pelo `thread_id` = `<id do usuário>:<conversa_id>`. Como o id do usuário vem do token, um usuário nunca alcança a memória de outro, mesmo conhecendo o `conversa_id`.
- Todas as tabelas ficam no schema `langgraph`, com RLS ligado e sem políticas: só o dono das tabelas (o backend, pela `SUPABASE_DB_URL`) acessa; a chave pública do navegador não.
- Todo dado de usuário (transcrições, documentos, mídias) tem `usuario_id`, e toda consulta filtra por ele.
- O pgvector do Supabase fica no schema `extensions`; a conexão usa `search_path = langgraph, extensions`.

### Autenticação (`api_v2/autenticacao.py`)

O Supabase deste projeto assina os tokens com chave assimétrica (ES256). O backend baixa as chaves públicas do JWKS uma vez por hora e valida localmente assinatura, validade (tolerância de 30 s de relógio), emissor (o projeto) e público (`authenticated`), sem chamar o Supabase a cada pedido. Um logout só invalida o token quando ele expira (até 1 hora). O cadastro está desligado no Supabase: o acesso é só por convite. As contas são compartilhadas com outros apps no mesmo Supabase, então o token também precisa trazer `multiagentes` em `app_metadata.apps` (campo que só o servidor altera); sem isso, `403`.

### Mídia (`grafo/midia/`, `dados/midias.py`)

Arquivos no bucket privado `midia`, em `<usuario_id>/...`. A política do bucket só deixa cada usuário acessar a própria pasta, e o backend fala com o Storage usando o token do próprio usuário: não existe chave de serviço no backend. Vídeos são gerados em segundo plano pelo Google; o estado fica na tabela `midias` e é consultado sob demanda.

### Frontend (`frontend/`)

- **App Router** (Next.js 16): páginas em `src/app/`.
- **Supabase SSR**: autenticação com cookies; `src/utils/supabase/proxy.ts` manda para `/login` quem não está logado.
- **`src/api/v2.ts`**: toda chamada leva `Authorization: Bearer <access_token>` da sessão do Supabase. `conversar()` lê o SSE de `POST /v2/chat` com `fetch` (o `EventSource` não envia cabeçalhos).
- **`src/hooks/useConversa.ts`**: aplica os eventos `texto`, `delegacao_inicio/fim`, `erro` e `fim` na resposta em andamento. A conversa aberta fica na URL (`?conversa=<id>`).
- **Zustand** (`store.ts`): mensagens, lista de conversas e, persistidos no `localStorage`, modelo escolhido e pastas de projeto.

## Fluxo de uma Mensagem

```
1. Usuário digita a mensagem; o frontend faz POST /v2/chat com o token
2. O backend valida o token, aplica os limites e registra a conversa (título = começo da 1ª mensagem)
3. O orquestrador roda com thread_id = <usuário>:<conversa>, carregando a memória do checkpointer
4. Se precisar, aciona especialistas (acionar_<nome>); cada um usa as próprias ferramentas
5. O servidor repassa por SSE: inicio, delegacao_inicio/fim, texto (pedaços), erro, fim
6. O frontend mostra os especialistas trabalhando e o texto chegando
```

## Providers de LLM Suportados

| Provider | Variável de Ambiente | Uso |
|----------|---------------------|-----|
| OpenAI | `OPENAI_API_KEY` | Modelos padrão (gpt-5.4-mini/nano), embeddings, transcrição (obrigatória) |
| Anthropic | `ANTHROPIC_API_KEY` | Modelos Claude no seletor (opcional) |
| Google | `GOOGLE_API_KEY` | Imagens e vídeos do Criador de Mídia (opcional) |
| Tavily | `TAVILY_API_KEY` | Busca web (opcional; sem ela, DuckDuckGo) |

## Decisões de Design

**Por que LangGraph em vez de Agno? (dez/2026)**
O projeto nasceu em Agno, que oferecia API simples para multi-agentes. Em 2026 o LangGraph virou o padrão de mercado (cerca de 20x mais downloads), com checkpointer oficial em Postgres, controle explícito do fluxo e documentação ampla. Como o objetivo do projeto é aprender, a migração foi feita em fases, com os dois backends convivendo até a remoção do Agno.

**Por que especialistas como ferramentas, e não a biblioteca `langgraph-supervisor`?**
É o padrão recomendado na LangChain 1.x para equipes de agentes, e a biblioteca de supervisor está sem atualização desde nov/2025.

**Por que o Storage com o token do usuário, e não com uma chave de serviço?**
A chave de serviço ignora todas as políticas; se vazasse, abriria todos os arquivos. Com o token do usuário, a própria política do bucket garante que cada um só acessa a sua pasta, e o backend não precisa guardar um segredo a mais.

**Por que guardar só o texto das transcrições?**
O Copywriter só usa o texto. Guardar o vídeo custaria armazenamento sem uso.

**Por que SSE em vez de WebSocket?**
SSE é mais simples com proxies reversos (Nginx), não requer handshake bidirecional e serve bem ao streaming de respostas de LLM.
