#!/usr/bin/env sh
set -eu
if [ ! -d ".venv" ]; then
  echo "Create a venv and install dependencies first. See README.md."
  exit 1
fi
. .venv/bin/activate
exec uvicorn app.main:app --host "${QA_HOST:-127.0.0.1}" --port "${QA_PORT:-8000}"
