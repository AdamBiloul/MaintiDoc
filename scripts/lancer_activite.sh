#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p data/runtime
if [ -z "${MAINTIDOC_DB_PASSWORD:-}" ]; then
    if [ ! -s data/runtime/activite-password ]; then
        (umask 077; openssl rand -hex 24 > data/runtime/activite-password)
    fi
    MAINTIDOC_DB_PASSWORD=$(cat data/runtime/activite-password)
fi
export MAINTIDOC_DB_PASSWORD
export MAINTIDOC_LLM="${MAINTIDOC_LLM:-qwen3-vl:4b-instruct}"
docker compose -f compose.activite.yaml up -d --wait
.venv/bin/python scripts/start_ollama.py
exec .venv/bin/python -m streamlit run ui/activite.py --server.address 127.0.0.1 --server.port 8511
