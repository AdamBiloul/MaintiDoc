#!/bin/zsh
set -eu
cd -- "${0:A:h}"
export PATH="/opt/homebrew/bin:$PATH"
if ! .venv/bin/python -c 'import telegram' 2>/dev/null; then
  print -u2 "Installe les dépendances avec .venv/bin/python -m pip install -r requirements-telegram.txt"
  exit 1
fi
if ! curl -fs --max-time 3 http://127.0.0.1:8000/health >/dev/null ||
   ! curl -fs --max-time 3 http://127.0.0.1:11435/api/version >/dev/null; then
  print -u2 "Démarre MaintiDoc et Ollama avant de lancer Telegram."
  exit 1
fi
exec .venv/bin/python -m maintidoc.telegram_bot --local
