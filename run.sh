#!/usr/bin/env bash
# Chạy demo: cài đặt lần đầu, build giao diện, mở http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  for p in "${PYTHON:-}" python3 python3.14 python3.13 python3.12 python3.11; do
    if [ -n "$p" ] && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then FOUND="$p"; break; fi
  done
  [ -n "${FOUND:-}" ] || { echo "Cần Python 3.11 trở lên. Đặt PYTHON=/đường/dẫn/python rồi chạy lại." >&2; exit 1; }
  "$FOUND" -m venv .venv
fi
.venv/bin/python -c "import fastapi, reportlab, scipy" 2>/dev/null || .venv/bin/python -m pip install -q -e ./core -e ./api
if [ ! -d frontend/dist ]; then (cd frontend && npm ci --silent && npm run build); fi
echo "CoverCity: http://localhost:${PORT:-8000}"
PYTHONPATH=core/src:api/src exec .venv/bin/python -m uvicorn covercity_api.main:app --port "${PORT:-8000}"
