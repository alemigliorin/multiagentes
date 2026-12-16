#!/usr/bin/env bash
# Encerra os processos que estão escutando nas portas do Multiagentes (8000 e 3000).
set -uo pipefail
quiet=${1:-}

say() { [ "$quiet" = "--quiet" ] || echo "$@"; }

say "#################################################"
say "#  Encerrando Multiagentes                      #"
say "#################################################"

for port in 8000 3000; do
  pids=$(lsof -ti "tcp:$port" -sTCP:LISTEN 2>/dev/null || true)
  if [ -n "$pids" ]; then
    say "  Porta $port: encerrando PID(s) $(echo $pids | tr '\n' ' ')"
    kill $pids 2>/dev/null || true
  else
    say "  Porta $port: livre"
  fi
done

sleep 1
say "Pronto."
