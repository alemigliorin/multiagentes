# Multiagentes — Frontend

Interface de chat do Multiagentes: login pelo Supabase, conversas com o orquestrador, aviso de qual especialista está trabalhando, envio de PDFs e vídeos e galeria de mídia.

Next.js 16 (App Router), React 18, TypeScript, Tailwind CSS, Zustand e nuqs. Fala só com o backend do projeto (`/v2/...`), mandando o token do Supabase em cada chamada.

## Rodar

Pré-requisitos: Node 22 e pnpm (a versão fica fixada em `package.json`, campo `packageManager`).

```bash
cp .env.example .env.local   # preencha a URL e a chave pública do Supabase
pnpm install
pnpm dev                     # http://localhost:3000
```

O backend precisa estar em `http://localhost:8000`. Para subir os dois juntos, use `./start.sh` na raiz do projeto.

## Verificar

```bash
pnpm run validate            # ESLint, Prettier e tipos
pnpm run build
pnpm exec playwright test    # E2E; precisa do Chromium do Playwright e da porta 3000 livre
```

## Onde está o quê

| Pasta | Conteúdo |
|-------|----------|
| `src/app/` | Páginas: `/` (chat) e `/login` |
| `src/api/v2.ts` | Chamadas à API e leitor do streaming (SSE) |
| `src/hooks/useConversa.ts` | Abrir, criar e enviar mensagens nas conversas |
| `src/store.ts` | Estado da tela (Zustand) |
| `src/components/chat/` | Lateral, área do chat e mensagens |
| `src/components/ui/` | Componentes de interface (botões, menus, Markdown) |
| `src/utils/supabase/` | Clientes do Supabase e o proxy que exige login |
| `e2e/` | Teste do Playwright |

Arquitetura completa em [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) e deploy em [`docs/DEPLOY.md`](../docs/DEPLOY.md).

## Origem

O frontend começou como o template Agent UI da Agno (licença MIT, em `LICENSE`) e foi reescrito para a API própria do projeto.
