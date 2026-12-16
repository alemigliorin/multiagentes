#!/bin/bash
# Deploy na VPS: atualiza o código para a main do GitHub, builda as imagens e reinicia os containers.
set -euo pipefail

COMPOSE_FILE="docker-compose.prod.yml"
cd "$(dirname "$0")/.."

echo "Iniciando deploy do Multiagentes..."

# 1. Variáveis obrigatórias no .env (confere só se estão preenchidas; não mostra valores)
if [ ! -f .env ]; then
    echo "Erro: falta o arquivo .env na raiz do projeto. Crie a partir do .env.example."
    exit 1
fi
OBRIGATORIAS=(OPENAI_API_KEY SUPABASE_DB_URL NEXT_PUBLIC_SUPABASE_URL NEXT_PUBLIC_SUPABASE_ANON_KEY NEXT_PUBLIC_API_URL CORS_ORIGINS)
faltando=()
for var in "${OBRIGATORIAS[@]}"; do
    grep -Eq "^${var}=.+" .env || faltando+=("$var")
done
if [ ${#faltando[@]} -gt 0 ]; then
    echo "Erro: preencha no .env: ${faltando[*]}"
    exit 1
fi
echo "Variáveis obrigatórias presentes."

# 2. Código igual ao da main no GitHub.
#    reset --hard (e não pull) porque o histórico do repositório já foi reescrito uma vez;
#    para não perder nada, recusa se houver alteração local em arquivo versionado.
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "Erro: há alterações locais em arquivos versionados (git status). Resolva antes do deploy."
    exit 1
fi
git fetch origin main
git reset --hard origin/main
echo "Código em $(git log --oneline -1)."

# 3. Build local das imagens e reinício (remove containers de serviços que não existem mais)
docker compose -f "$COMPOSE_FILE" up -d --build --remove-orphans

# 4. Limpa imagens sem uso
docker image prune -f

docker compose -f "$COMPOSE_FILE" ps
echo "Deploy finalizado."
