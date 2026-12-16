# Scripts de diagnóstico

Verificações manuais contra serviços reais (banco, OpenAI, Tavily, Google). Não fazem parte do pytest e exigem `backend/.env` com chaves válidas.

Rode a partir de `backend/`, como módulo:

```bash
uv run python -m scripts.diagnostico.diag_db_conn
```

| Script | O que verifica |
|---|---|
| `diag_db_conn` | Conexão com o Postgres do Supabase |
| `diag_pdf_init` | Inicialização da base de PDFs (PgVector) |
| `diag_orq` | Uma execução do orquestrador |
| `diag_search` | Busca web do pesquisador (Tavily) |
| `diag_search_perf` | Tempo de resposta da busca Tavily |
| `diag_media` | Geração de imagem (Google) |
| `diag_rotas` | Lista as rotas expostas pela API |

Estes scripts dependem do Agno e serão substituídos na migração para LangGraph.
