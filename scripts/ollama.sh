#!/usr/bin/env bash
# Gerencia o Ollama local para o Caderno: sobe o servidor, baixa os modelos que faltam e os deixa CARREGADOS
# na memória (keep_alive infinito), aguardando as requisições do backend.
#
#   scripts/ollama.sh up       sobe o servidor (se preciso), baixa o que falta e carrega os modelos
#   scripts/ollama.sh status   servidor e modelos carregados
#   scripts/ollama.sh warm     (re)carrega os modelos sem reiniciar o servidor
#   scripts/ollama.sh down     descarrega os modelos e para o servidor iniciado por este script
#   scripts/ollama.sh logs     acompanha o log do servidor
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"
if [ -f .env ]; then set -a; . ./.env; set +a; fi   # .env é local e ignorado pelo git

URL="${LABIA_OLLAMA_URL:-http://127.0.0.1:11434}"
case "$URL" in
  http://127.0.0.1:*|http://localhost:*) ;;
  *) echo "LABIA_OLLAMA_URL deve apontar para localhost (recebido: $URL). Dentro do Docker o compose já usa host.docker.internal." >&2; exit 1 ;;
esac
HOSTPORT="${URL#http://}"
EMB="${CADERNO_EMB_MODELO:-nomic-embed-text}"
VISAO="${CADERNO_VISAO_MODELO:-qwen2.5vl:3b}"
LLM="${CADERNO_LLM_MODELO:-qwen3:4b}"
MODELOS=("$EMB" "$VISAO" "$LLM")
RUNTIME="$RAIZ/runtime"; PIDFILE="$RUNTIME/ollama.pid"; LOG="$RUNTIME/ollama.log"
mkdir -p "$RUNTIME"

rodando()  { curl -fsS --max-time 2 "$URL/api/version" >/dev/null 2>&1; }
exige_ollama() { command -v ollama >/dev/null || { echo "ollama não encontrado no PATH (brew install ollama, ou instale o app)." >&2; exit 1; }; }

iniciar_servidor() {
  if rodando; then
    if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then echo "servidor já iniciado por este script (pid $(cat "$PIDFILE"))"; return; fi
    echo "AVISO: já existe um Ollama rodando que não foi iniciado por este script (ex.: o app do Mac)."
    echo "       Ele descarrega modelos ociosos após ~5 min. Para mantê-los carregados, feche o app e rode: make ollama-up"
    return
  fi
  exige_ollama
  echo "iniciando ollama serve em $HOSTPORT (log: runtime/ollama.log)..."
  # KEEP_ALIVE=-1: nunca descarrega, nem quando o backend não envia keep_alive nas requisições.
  OLLAMA_HOST="$HOSTPORT" OLLAMA_KEEP_ALIVE=-1 OLLAMA_MAX_LOADED_MODELS=3 OLLAMA_NUM_PARALLEL=2 \
    nohup ollama serve >>"$LOG" 2>&1 &
  echo $! >"$PIDFILE"
  for _ in $(seq 1 60); do rodando && { echo "servidor no ar"; return; }; sleep 0.5; done
  echo "o servidor não respondeu em 30 s; veja $LOG" >&2; exit 1
}

baixar_faltantes() {
  exige_ollama
  local lista; lista="$(OLLAMA_HOST="$HOSTPORT" ollama list 2>/dev/null | awk 'NR>1{print $1}')"
  for m in "${MODELOS[@]}"; do
    if grep -qx -- "$m" <<<"$lista" || grep -qx -- "$m:latest" <<<"$lista"; then echo "  ok      $m"
    else echo "  baixando $m ..."; OLLAMA_HOST="$HOSTPORT" ollama pull "$m"; fi
  done
}

post() { curl -fsS --max-time "${3:-600}" -H 'Content-Type: application/json' -d "$2" "$URL$1" >/dev/null; }

carregar() {
  echo "carregando modelos (keep_alive infinito)..."
  # prompt vazio só carrega o modelo na memória, sem gerar texto
  post /api/embed    "{\"model\":\"$EMB\",\"input\":\"aquecimento\",\"keep_alive\":-1}"   && echo "  carregado $EMB (embeddings)"
  post /api/generate "{\"model\":\"$VISAO\",\"prompt\":\"\",\"keep_alive\":-1}"            && echo "  carregado $VISAO (visão)"
  post /api/generate "{\"model\":\"$LLM\",\"prompt\":\"\",\"keep_alive\":-1}"              && echo "  carregado $LLM (chat)"
}

status() {
  if rodando; then echo "servidor: no ar em $URL ($(curl -fsS "$URL/api/version"))"; else echo "servidor: parado"; return 1; fi
  OLLAMA_HOST="$HOSTPORT" ollama ps
}

descarregar() {
  rodando || return 0
  for m in "$VISAO" "$LLM"; do post /api/generate "{\"model\":\"$m\",\"prompt\":\"\",\"keep_alive\":0}" 30 || true; done
  post /api/embed "{\"model\":\"$EMB\",\"input\":\"x\",\"keep_alive\":0}" 30 || true
}

parar() {
  descarregar
  if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    kill "$(cat "$PIDFILE")" && rm -f "$PIDFILE" && echo "servidor parado"
  else
    rm -f "$PIDFILE"; rodando && echo "o Ollama em execução não foi iniciado por este script; modelos descarregados, servidor mantido." || echo "servidor já estava parado"
  fi
}

case "${1:-up}" in
  up)     iniciar_servidor; baixar_faltantes; carregar; echo; status ;;
  warm)   rodando || { echo "servidor parado; use: up" >&2; exit 1; }; carregar; echo; status ;;
  status) status ;;
  down)   parar ;;
  logs)   exec tail -f "$LOG" ;;
  *)      sed -n '2,10p' "$0"; exit 2 ;;
esac
