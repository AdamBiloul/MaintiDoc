#!/bin/zsh
set -eu
cd -- "${0:A:h}"
export PATH="/opt/homebrew/bin:$PATH"
export MAINTIDOC_UI_PORT="${MAINTIDOC_UI_PORT:-8510}"
export MAINTIDOC_LLM="qwen3-vl:4b-instruct"
export MAINTIDOC_RERANKER="off"
export MAINTIDOC_OLLAMA_URL="http://127.0.0.1:11435"

# Le profil CPU permet aussi de lancer la démo sans accès à Metal.
LLAMA_ARG_DEVICE=none LLAMA_ARG_FIT=off LLAMA_ARG_KV_OFFLOAD=0 \
  .venv/bin/python scripts/start_ollama.py
.venv/bin/python scripts/start_demo.py

for tentative in {1..45}; do
  if curl -fs --max-time 2 "$MAINTIDOC_OLLAMA_URL/api/version" >/dev/null &&
     curl -fs --max-time 2 http://127.0.0.1:8000/health >/dev/null &&
     curl -fs --max-time 2 http://127.0.0.1:${MAINTIDOC_UI_PORT}/_stcore/health >/dev/null; then
    print "MaintiDoc est prêt. Ouvre http://127.0.0.1:${MAINTIDOC_UI_PORT}"
    open "http://127.0.0.1:${MAINTIDOC_UI_PORT}"
    exit 0
  fi
  sleep 1
done
print -u2 "Le démarrage a pris trop de temps. Les journaux sont dans data/runtime/."
exit 1
