#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "${CODESPACES:-}" != "true" ]]; then
  echo "Execute este script no GitHub Codespaces."
  exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -q -r requirements.txt
.venv/bin/python scripts/create_demo.py
exec .venv/bin/python -u app.py
