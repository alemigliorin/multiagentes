# Funcionalidades

## Agentes

Um orquestrador conversa com o usuário e delega aos especialistas. Os prompts ficam em `backend/prompts/<nome>.md`.

| Agente | Ferramentas | O que faz |
|--------|-------------|-----------|
| **Orquestrador** (`orquestrador`) | `acionar_<especialista>` | Entende o pedido, delega e consolida a resposta. Modelo escolhido pelo usuário (padrão `ORCHESTRATOR_MODEL_ID`) |
| **Pesquisador** (`pesquisador`) | `busca_rapida`, `busca_profunda` | Dados reais e atualizados da internet |
| **Copywriter** (`copywriter`) | `busca_rapida`, `listar_criadores`, `roteiros_do_criador` | Roteiros de Reels/TikTok, copies e funis, modelando o estilo de criadores da base de roteiros |
| **Jurídico** (`juridico`) | — | Revisão de compliance (CDC, LGPD, CONAR, políticas de anúncios) |
| **Criador de Experts** (`criador_experts`) | — | Big Idea, persona, posicionamento, voz e matriz de conteúdo |
| **Agente de PDF** (`agente_pdf`) | `listar_documentos`, `buscar_nos_documentos` | Consulta os PDFs indexados pelo usuário, citando documento e página |
| **Criador de Mídia** (`criador_midia`) | `gerar_imagem`, `gerar_video`, `consultar_status_video` | Imagens (Imagen 4) e vídeos curtos (Veo 3.1). Sem `GOOGLE_API_KEY`, avisa que está indisponível |

Os especialistas usam `DEFAULT_MODEL_ID`, não guardam memória entre chamadas e recebem o mesmo contexto de usuário do orquestrador: todo dado que consultam é do próprio usuário.

### Planejador de Viagens

Atende o portal de viagens, fora da equipe do orquestrador: o portal chama a rota de análise e fala só com ele (veja [Portal de viagens](#portal-de-viagens)). Usa `VIAGENS_MODEL_ID` (padrão `gpt-5.4-mini`) e a `busca_rapida` (até 8 buscas por análise). Recebe a viagem inteira (dias, atividades, reservas sem código nem contato, tarefas e custos) e devolve propostas estruturadas; não grava nada. Requisito oficial (documento de entrada, vacina, regra de menores) só vale com link do órgão emissor; sem ele, o item vem com `confirmado: false`. Prompt em `backend/prompts/planejador_viagens.md`.

## Busca Web

`busca_rapida` (Tavily `basic`) e `busca_profunda` (Tavily `advanced`). Sem `TAVILY_API_KEY`, ou se o Tavily falhar, as duas caem para o DuckDuckGo. Timeouts em `TAVILY_TIMEOUT_RAPIDA` e `TAVILY_TIMEOUT_PROFUNDA`.

## API

Roda em `http://127.0.0.1:8000` (`uv run main.py`). Todas as rotas, menos `/health`, exigem `Authorization: Bearer <access_token do Supabase>`. Sem token ou com token inválido/expirado → `401`. Conta sem a permissão `multiagentes` → `403` (nas rotas do portal de viagens, a permissão exigida é `viagens`). Cada usuário só vê e altera os próprios dados (de outro usuário → `404`).

**Limites por usuário:** uma resposta em andamento por vez e até 30 mensagens por minuto; acima disso → `429`. CORS liberado só para as origens de `CORS_ORIGINS` e para `VIAGENS_ORIGEM` (o portal).

### Chat

**`POST /v2/chat`** — envia uma mensagem e recebe a resposta em streaming (Server-Sent Events).

```json
{"mensagem": "Qual a cotação do dólar?", "conversa_id": "opcional", "modelo": "opcional, ex: claude-sonnet-5-5"}
```

Sem `conversa_id`, uma conversa nova é criada; o id aceita só letras, números, `-` e `_` (até 100). Sem `modelo`, usa `ORCHESTRATOR_MODEL_ID`. Modelo fora da lista → `400`; mensagem vazia, maior que 100 mil caracteres ou id inválido → `422`.

| Evento | Dados | Quando |
|---|---|---|
| `inicio` | `conversa_id`, `modelo` | Sempre o primeiro |
| `delegacao_inicio` | `agente`, `tarefa` | O orquestrador acionou um especialista |
| `delegacao_fim` | `agente` | O especialista terminou |
| `texto` | `conteudo` | Pedaço da resposta do orquestrador |
| `erro` | `mensagem` | Falha durante a execução (encerra o stream) |
| `fim` | `conversa_id` | Resposta completa |

**`GET /v2/modelos`** — modelo padrão e lista de modelos aceitos (OpenAI e Anthropic).

### Conversas

- **`GET /v2/conversas`** — `conversa_id`, `titulo`, `criada_em`, `atualizada_em`, da mais recente para a mais antiga, até 200. O título é o começo da primeira mensagem.
- **`GET /v2/conversas/{conversa_id}`** — histórico (`papel`: `usuario`/`assistente`, `conteudo`).
- **`DELETE /v2/conversas/{conversa_id}`** — apaga a conversa e a memória dela (`204`).

### Documentos (PDF)

Até 20 MB por arquivo (`413` acima disso; `400` se não for PDF; `422` se o PDF não tiver texto extraível, como um digitalizado).

- **`POST /v2/documentos`** (multipart, campo `arquivo`) — indexa o PDF na base do usuário: texto por página, trechos de até 1.500 caracteres com 200 de sobreposição, embeddings `text-embedding-3-small`. `201` com `documento_id`, `nome`, `paginas`, `trechos`.
- **`POST /v2/documentos/extrair`** — só extrai o texto (até 90 mil caracteres; `truncado` indica corte), para anexar a uma mensagem.
- **`GET /v2/documentos`** — documentos do usuário. **`DELETE /v2/documentos/{id}`** — apaga o documento e seus trechos.

### Mídia

Arquivos no bucket privado `midia` do Supabase Storage, em `<usuario_id>/...`; a política do bucket só deixa cada usuário acessar a própria pasta. Vídeos são gerados em segundo plano: o Criador de Mídia devolve um ID e consulta depois com `consultar_status_video`.

- **`GET /v2/midia`** — imagens e vídeos do usuário (`estado`: `pronta`, `processando` ou `falhou`), com links assinados válidos por 7 dias.

### Transcrições de criadores

Base de roteiros do Copywriter.

- **`POST /v2/transcricoes`** (multipart: `criador` e `arquivo`) — transcreve um vídeo ou áudio (mp3, mp4, m4a, wav, webm, ogg, mpeg; até 25 MB, limite da OpenAI) com `gpt-4o-mini-transcribe` e guarda só o texto. O arquivo é descartado. O nome do criador é normalizado (`Jeff Nippard` → `jeff_nippard`).
- **`GET /v2/transcricoes`** — criadores e quantidade de roteiros de cada um.

### Portal de viagens

Exige a permissão `viagens` (não a `multiagentes`): quem só usa o portal não acessa o chat. No portal, os botões **Revisar viagem** e **Gerar checklist** chamam esta rota; cada proposta fica guardada como pendente e vira tarefa só quando alguém clica em **Criar tarefa** (ou some com **Descartar**), na hora ou depois, no painel **Ver propostas** (veja [viagens/README.md](../viagens/README.md)). A CSP do portal (`viagens/nginx.conf`) libera `https://api.migliorinlabs.cloud`: se o endereço da API mudar, mude lá também.

### Sugerir roteiro (`POST /v2/viagens/{id}/analise` com `tipo = "roteiro"`)

Mesma rota e mesmos eventos da revisão, com outro agente (`sugestor_roteiro`, mesmo modelo e mesma busca, até 8 buscas). Sugere o roteiro só dos dias da viagem sem dia montado ou com até 2 atividades, uma proposta por dia (`tipo = "dia"`, título "Roteiro de dd/mm (dia): tema", `dados` com `data`, `titulo`, `local`, `dica` e `atividades`). Datas fora dessa lista e datas repetidas são descartadas. Quando nenhum dia precisa de sugestão, a rota responde na hora, sem chamar o modelo e sem contar no limite. No portal, **Sugerir roteiro** (aba Roteiro); **Adicionar ao roteiro** cria o dia ou completa o existente (preenche título, cidade e dica vazios, sem apagar nada) e acrescenta as atividades que ainda não estão lá.

### Montar viagem com IA (`POST /v2/viagens/rascunhos` e `POST /v2/viagens/rascunhos/{id}/mensagens`)

Fase 3c, conversa e rascunho. A primeira rota abre um rascunho compartilhado pela família (tabela `viagens.rascunhos`) e conta no limite de conversas novas (`VIAGENS_CONVERSAS_DIA`, 10 por pessoa em 24 horas). A segunda recebe `{"texto": "..."}` (até 4 000 caracteres), grava a mensagem em `viagens.mensagens` (o outro membro a vê pelo realtime) e responde em SSE com os eventos `inicio`, `busca` (até 3 por mensagem), `resultado` (`resposta`, `etapa`, `esboco`, `titulo`) e `fim`, ou `erro`. O agente `condutor_viagem` (`VIAGENS_MODEL_ID`, com `busca_rapida`) recebe o perfil da família (`viagens.viajantes`, com a idade de cada um calculada na data da viagem), as 5 viagens passadas com custos reais, o esboço atual e as últimas 30 mensagens, e devolve o esboço inteiro atualizado nas etapas entender, destino, esqueleto e detalhes. O backend descarta link que não veio de uma busca desta vez nem já estava no esboço, e item de atenção sem link conferido nunca fica como confirmado. Limites: uma mensagem de cada vez, `VIAGENS_MENSAGENS_DIA` (150) por pessoa em 24 horas e `VIAGENS_MENSAGENS_RASCUNHO` (60) mensagens da família por rascunho; rascunho arquivado responde 409. No portal, **Montar viagem com IA** na tela inicial, seção **Em planejamento** e a tela do rascunho, com a conversa de um lado e o esboço ao vivo do outro. Rascunho arquivado fica em **Rascunhos arquivados**, recolhido no fim da tela inicial, com **Reabrir** e, só para o administrador, **Apagar** (de vez, com a conversa; a viagem criada a partir dele não é afetada).

### Plano da viagem (`POST /v2/viagens/rascunhos/{id}/plano`)

Fase 3c, do esboço à viagem. Recebe `{"inicio": "AAAA-MM-DD", "fim": "AAAA-MM-DD"}` (até 31 dias) e exige destino escolhido no esboço (senão 409). O agente `montador_viagem` (`VIAGENS_MODEL_ID`, até 6 buscas) recebe o esboço, o perfil da família com as idades na data da viagem e as viagens passadas, e devolve o plano: resumo, um dia por data com atividades, tarefas (documentos primeiro, prazo contado de trás para frente), reservas "a reservar" e custos em blocos com mínimo e máximo. O backend confere tudo antes de gravar em `esboco.plano`: só dias dentro da viagem e um por data; link só se veio de uma busca (a fonte vai na nota da tarefa e no link da reserva); documento sem fonte conferida leva "A confirmar no órgão emissor."; prazo depois do embarque vira a véspera e prazo vencido vira hoje. Eventos SSE `inicio`, `busca`, `resultado` (`plano`), `fim` ou `erro`; conta no limite diário das análises. No portal, **Montar plano da viagem** pede as datas e mostra a prévia; **Criar viagem** grava a viagem com dias, atividades, tarefas, reservas e custos (no formato do Importar) e fecha o rascunho (`situacao = 'criado'`, `viagem_id`). Depois, **Revisar viagem** passa o Planejador na viagem nova.

### Colar confirmação (`POST /v2/viagens/{id}/confirmacao`)

Recebe `{"texto": "..."}` (20 a 20 000 caracteres), o texto de um e-mail de confirmação de reserva, e devolve os dados lidos sem gravar nada: `reconhecida`, `resumo`, `reserva` (tipo, título, situação, data, hora, código, contato, nota), `custo` (item, valor, moeda, pago) e os ids da reserva, do custo e da tarefa aberta que a confirmação resolve (`reserva_id`, `custo_id`, `tarefa_id`, ou `null`). O modelo (`VIAGENS_MODEL_ID`, sem busca) recebe as listas da viagem numeradas e responde números; o backend troca por ids e descarta número fora da lista. O texto colado vai delimitado e vale só como dado. Exige a permissão `viagens` (a conta só de leitura recebe 403) e conta no mesmo limite diário das análises. No portal, **Colar confirmação** (aba Reservas) abre um formulário editável com a reserva, o custo e a tarefa; só grava quando a pessoa clica em **Gravar**, com a conta dela.

**`POST /v2/viagens/{viagem_id}/analise`** — corpo `{"tipo": "revisao" | "checklist"}`. O backend lê a viagem com as claims do token de quem pediu (as regras de acesso do schema `viagens` valem como no navegador); sem acesso ou inexistente → `404`. Responde em streaming (SSE):

| Evento | Dados | Quando |
|--------|-------|--------|
| `inicio` | `tipo` | Começou a análise |
| `busca` | `consulta` | O Planejador pesquisou na web |
| `resultado` | `resumo`, `itens` | Propostas prontas |
| `fim` | — | Terminou |
| `erro` | `mensagem` | Falhou (o limite é liberado) |

O `resultado` traz `resumo`, `itens` e `repetidas`. Cada item já vem gravado em `viagens.propostas` como pendente, em nome de quem pediu (o RLS vale), com `id`, `origem` (`revisao` ou `checklist`), `tipo` (`tarefa`), `titulo`, `detalhe`, `grupo`, `gravidade` (`alta`, `media`, `baixa`), `prazo` (data ou `null`), `fonte` (link ou `null`), `confirmado` e `situacao`. Propostas que repetem uma já registrada na viagem (pendente, aceita ou descartada, comparando o título sem acento, caixa nem pontuação) não são gravadas e contam em `repetidas`; o Planejador também recebe essa lista para não sugerir de novo o que a família descartou. Limite: uma análise por vez e `VIAGENS_LIMITE_DIARIO` (padrão 20) a cada 24 horas por usuário → `429`. O limite fica em memória e zera a cada deploy.

**`GET /v2/viagens/capa?destino=...`** — foto de capa sugerida para um destino: a foto de abertura do artigo da Wikipédia em português (depois em inglês e, por fim, uma busca de fotos no Wikimedia Commons), sem bandeira, brasão, logotipo nem imagem em pé ou pequena. Devolve `{url, pagina}` (miniatura de 1600 px no Wikimedia) ou `404`. Não grava nada; exige a permissão `viagens`. O portal usa ao criar ou importar uma viagem sem capa e quando a capa fica em branco ao editar; a foto também pode ser trocada à mão (endereço ou arquivo enviado).

**`GET /v2/viagens/{viagem_id}/roteiro.pdf`** — o roteiro em PDF, montado a partir do banco: capa com período, resumo, lista dos dias e todas as reservas, depois um dia por página com a programação e as reservas daquele dia. Com `?dia=AAAA-MM-DD`, só a página desse dia (dia fora da viagem → `404`; data inválida → `422`). Leva código e contato das reservas, que é o que se usa sem internet; não leva links (no papel não abrem), tarefas nem custos. Aceita a permissão `viagens` (botão **Roteiro em PDF** no portal) ou `viagens-leitura` (o Hermes, que pede o mesmo arquivo). Responde `application/pdf` com `Content-Disposition: attachment`. Gerado com fpdf2 e fontes padrão do PDF: acentos saem certos, emoji é descartado.

### Saúde

**`GET /health`** — `{"status": "ok", "versao": "<commit>"}` (público). Em produção, `versao` é o commit da imagem no ar; localmente, `local`.

## Autenticação

Login por e-mail e senha no Supabase Auth, só por convite (cadastro desligado no painel do Supabase). As mesmas contas servem a outros apps da família (como o portal de viagens); quem usa o Multiagentes é quem tem `multiagentes` em `app_metadata.apps`. Num `403`, o frontend renova a sessão e tenta uma vez, porque a permissão vai dentro do token e um token antigo ainda não a traz. O frontend guarda a sessão em cookies e envia o `access_token` a cada chamada; o backend valida o token localmente (veja [ARCHITECTURE.md](ARCHITECTURE.md#autenticação-api_v2autenticacaopy)).

## Frontend

- **Barra lateral:** nova conversa, busca e pastas de projeto (só no navegador), lista de agentes, conversas do servidor (abrir e apagar), seletor do modelo do orquestrador, tema e sair.
- **Mensagens:** mostram quais especialistas estão trabalhando; respostas em Markdown; links para `.mp4` viram player.
- **Ferramentas do campo de mensagem:** anexar PDF à mensagem (só o texto vai junto), indexar PDF na base de documentos, transcrever vídeo de criador e ver as imagens e vídeos gerados.

## Chat de Terminal

```bash
cd backend
uv run python -m scripts.conversar [--modelo claude-sonnet-5-5] [--conversa ID]
```

Pede e-mail e senha (não exibidos nem gravados), faz login no Supabase e conversa com a API local. Comandos: `/modelo`, `/nova`, `/historico`, `/conversas`, `/sair`.
