#!/usr/bin/env bash
# Inicia o Multiagentes no Mac/Linux: backend (porta 8000) e frontend (porta 3000).
# Os dois rodam neste terminal, com a saída identificada. Ctrl+C encerra ambos.
set -euo pipefail
cd "$(dirname "$0")"

echo "#################################################"
echo "#  Iniciando Multiagentes (Backend + Frontend)  #"
echo "#################################################"
echo

# Node 22 do Homebrew é "keg-only": garante que esteja no PATH
if ! command -v node >/dev/null && [ -d /opt/homebrew/opt/node@22/bin ]; then
  export PATH="/opt/homebrew/opt/node@22/bin:$PATH"
fi

echo "[1/4] Verificando ferramentas e arquivos .env..."
for cmd in uv pnpm node; do
  command -v "$cmd" >/dev/null || { echo "[ERRO] '$cmd' não encontrado. Veja o README."; exit 1; }
done
if [ ! -f backend/.env ]; then
  if [ -f .env ]; then
    echo "  Copiando .env da raiz para backend/"
    cp .env backend/.env
  else
    echo "[ERRO] backend/.env não encontrado. Crie a partir de backend/.env.example."
    exit 1
  fi
fi
[ -f frontend/.env.local ] || echo "  [AVISO] frontend/.env.local não encontrado: o login não vai funcionar."

echo "[2/4] Encerrando instâncias anteriores..."
./stop.sh --quiet

echo "[3/4] Iniciando Backend API (porta 8000)..."
trap 'echo; echo "Encerrando..."; kill 0' INT TERM EXIT
(cd backend && uv run main.py 2>&1 | sed -u 's/^/[api] /') &

echo "[4/4] Iniciando Frontend (porta 3000)..."
(cd frontend && pnpm dev 2>&1 | sed -u 's/^/[web] /') &

echo
echo "Backend:  http://localhost:8000"
echo "Frontend: http://localhost:3000"
echo "Ctrl+C encerra os dois."
echo
wait
