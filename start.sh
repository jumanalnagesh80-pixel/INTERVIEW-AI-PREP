#!/usr/bin/env bash
# PrepMate AI — One-command launcher
# Usage: ./start.sh
set -e

echo "╔══════════════════════════════════════════╗"
echo "║  PrepMate AI — Starting...               ║"
echo "╚══════════════════════════════════════════╝"

# Install deps if needed
if ! python3 -c "import fastapi" 2>/dev/null; then
  echo "[setup] Installing Python dependencies..."
  pip install -r requirements_single.txt
fi

# Launch
echo "[run] Starting PrepMate on http://localhost:8000 ..."
python3 app_single.py
