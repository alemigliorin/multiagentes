# Multi-stage build para manter a imagem leve
FROM python:3.12-slim AS builder

# Instala o utilitário 'uv'
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/

WORKDIR /app

# Copia os arquivos de dependência
COPY pyproject.toml uv.lock* ./

# Instala as dependências de produção num environment isolado
RUN uv sync --frozen --no-install-project --no-dev

# ==========================================

FROM python:3.12-slim AS runtime

WORKDIR /app

# Copia as dependências do builder
COPY --from=builder /app/.venv /app/.venv

# Copia o código fonte do backend
COPY . .

# Adiciona o venv ao PATH global
ENV PATH="/app/.venv/bin:$PATH"

# Commit que gerou a imagem; o /health devolve esse valor
ARG VERSAO=local
ENV VERSAO=$VERSAO

# Roda sem root
RUN useradd --system --uid 1001 app
USER app

# Expõe a porta 8000
EXPOSE 8000

# Roda o servidor FastAPI
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
