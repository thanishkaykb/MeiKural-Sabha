#!/usr/bin/env sh
# Start MeiKural Sabha on http://localhost:8000 (Mac / Linux). Keep this terminal open.
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3 || command -v python)
if [ -z "$PY" ]; then echo "Python 3.10+ is not installed. Get it from https://www.python.org/downloads/"; exit 1; fi
"$PY" -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" || { echo "Python 3.10 or newer is needed."; exit 1; }
echo "Installing required packages (first time takes 1-2 minutes)..."
"$PY" -m pip install --disable-pip-version-check -q -r requirements.txt || "$PY" -m pip install --user -q -r requirements.txt || { echo "Package install failed."; exit 1; }
echo "Open http://localhost:8000 in your browser. Keep this terminal open; press Ctrl+C to stop."
( sleep 5; (command -v open >/dev/null && open http://localhost:8000) || (command -v xdg-open >/dev/null && xdg-open http://localhost:8000) ) >/dev/null 2>&1 &
cd backend && exec "$PY" -m uvicorn main:app --host 0.0.0.0 --port 8000 --proxy-headers
