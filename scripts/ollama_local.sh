#!/usr/bin/env bash
# Sobe, para ou consulta o Ollama instalado no Mac, como alternativa ao contêiner `ollama` do Compose.
# Fora do Docker o Ollama usa a GPU do Mac (Metal) e toda a memória da máquina.
#
#   scripts/ollama_local.sh start    sobe o servidor em segundo plano e baixa os modelos que faltam
#   scripts/ollama_local.sh stop     para o servidor que este script subiu
#   scripts/ollama_local.sh status   mostra a versão e os modelos carregados
#
# As opções são as mesmas do contêiner (docker-compose.yml), para que a comparação entre os dois seja justa.
# O servidor escuta só em 127.0.0.1. Os contêineres o alcançam por host.docker.internal.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$RAIZ/.ollama"            # já ignorado pelo git
PID="$DIR/local.pid"
LOG="$DIR/local.log"
PORTA=11434
URL="http://127.0.0.1:$PORTA"

export OLLAMA_HOST="127.0.0.1:$PORTA"
export OLLAMA_KEEP_ALIVE="${OLLAMA_KEEP_ALIVE:-30m}"
export OLLAMA_MAX_LOADED_MODELS=2
export OLLAMA_NUM_PARALLEL=1

# Os nomes dos modelos vêm do .env (se existir) e têm o mesmo padrão do docker-compose.yml.
valor() { local v; v="$(grep -E "^$1=" "$RAIZ/.env" 2>/dev/null | tail -1 | cut -d= -f2- || true)"; echo "${v:-$2}"; }
MODELOS=("$(valor NOTES_EMB_MODELO bge-m3)" "$(valor NOTES_LLM_MODELO qwen3:4b)" "$(valor NOTES_VISAO_MODELO qwen2.5vl:3b)")

no_ar() { curl -fsS -m 2 "$URL/api/version" >/dev/null 2>&1; }

iniciar() {
  command -v ollama >/dev/null || { echo "Ollama não encontrado. Instale com: brew install ollama" >&2; exit 1; }
  if no_ar; then
    if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then
      echo "Ollama local já está no ar (pid $(cat "$PID"))."
    else
      echo "A porta $PORTA já está em uso por outro Ollama, provavelmente o contêiner do Compose." >&2
      echo "Pare-o antes com: docker compose stop ollama" >&2
      exit 1
    fi
  else
    mkdir -p "$DIR"
    nohup ollama serve >"$LOG" 2>&1 &
    echo $! >"$PID"
    for _ in $(seq 1 30); do no_ar && break; sleep 1; done
    no_ar || { echo "O Ollama não respondeu em 30 s. Veja $LOG" >&2; exit 1; }
    echo "Ollama local no ar (pid $(cat "$PID"), log em $LOG)."
  fi
  local existentes; existentes="$(ollama list | awk 'NR>1 {print $1}')"
  for m in "${MODELOS[@]}"; do
    # `ollama list` mostra "nome:tag"; sem tag explícita o padrão é :latest
    case "$m" in *:*) alvo="$m" ;; *) alvo="$m:latest" ;; esac
    echo "$existentes" | grep -qx "$alvo" || { echo "baixando $m ..."; ollama pull "$m"; }
  done
  echo "Modelos prontos: ${MODELOS[*]}"
}

parar() {
  if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then
    kill "$(cat "$PID")"
    for _ in $(seq 1 15); do kill -0 "$(cat "$PID")" 2>/dev/null || break; sleep 1; done
    rm -f "$PID"
    echo "Ollama local parado."
  else
    rm -f "$PID"
    echo "Nenhum Ollama local iniciado por este script."
  fi
}

case "${1:-}" in
  start)  iniciar ;;
  stop)   parar ;;
  status) no_ar && { ollama --version 2>&1 | head -2; ollama ps; } || echo "Ollama local parado." ;;
  *) echo "uso: $0 start|stop|status" >&2; exit 2 ;;
esac
