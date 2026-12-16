#!/bin/bash
# Roda na VPS: baixa as imagens de uma versão (commit) publicadas no GHCR e sobe os containers.
#
# Quem chama normalmente é o GitHub Actions (.github/workflows/deploy.yml), por SSH. A chave dele está no
# authorized_keys com command="<pasta>/scripts/deploy.sh", então ela só consegue rodar este script, e a
# versão chega em SSH_ORIGINAL_COMMAND. À mão: ./scripts/deploy.sh <commit de 40 caracteres>
set -euo pipefail

COMPOSE_FILE="docker-compose.prod.yml"

principal() {
    local versao="${SSH_ORIGINAL_COMMAND:-${1:-}}"
    if [[ ! "$versao" =~ ^[0-9a-f]{40}$ ]]; then
        echo "Uso: deploy.sh <commit completo, 40 caracteres>"
        exit 2
    fi
    cd "$(dirname "$(readlink -f "$0")")/.."

    # 1. Variáveis obrigatórias no .env (confere só se estão preenchidas; não mostra valores)
    if [ ! -f .env ]; then
        echo "Erro: falta o arquivo .env na raiz do projeto. Crie a partir do .env.example."
        exit 1
    fi
    local faltando=()
    for var in OPENAI_API_KEY SUPABASE_DB_URL NEXT_PUBLIC_SUPABASE_URL NEXT_PUBLIC_SUPABASE_ANON_KEY CORS_ORIGINS; do
        grep -Eq "^${var}=.+" .env || faltando+=("$var")
    done
    if [ ${#faltando[@]} -gt 0 ]; then
        echo "Erro: preencha no .env: ${faltando[*]}"
        exit 1
    fi

    # 2. docker-compose.prod.yml e este script iguais aos da main (o código em si vem nas imagens).
    #    reset --hard, e não pull, porque o histórico do repositório já foi reescrito uma vez.
    if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
        echo "Erro: há alterações locais em arquivos versionados (git status). Resolva antes do deploy."
        exit 1
    fi
    git fetch -q origin main
    git reset -q --hard origin/main

    # 3. Baixa e sobe; --wait espera os healthchecks dos dois containers
    export VERSAO="$versao"
    echo "Subindo a versão ${versao:0:7}..."
    docker compose -f "$COMPOSE_FILE" pull -q
    docker compose -f "$COMPOSE_FILE" up -d --remove-orphans --wait --wait-timeout 180

    # 4. Limpa imagens sem uso
    docker image prune -f > /dev/null
    docker compose -f "$COMPOSE_FILE" ps
    echo "Versão ${versao:0:7} no ar."
}

# Numa linha só: o bash lê a linha inteira antes de executar, então trocar este arquivo no git reset é seguro
principal "$@"; exit $?
