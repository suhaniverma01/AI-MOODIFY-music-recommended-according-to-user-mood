#!/usr/bin/env bash
# Mac / Linux launcher:  bash start_moodify.sh
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3 || command -v python) || { echo "Install Python 3 from https://www.python.org/downloads/ and run again."; exit 1; }
[ -x venv/bin/python ] || { echo "First-time setup..."; "$PY" -m venv venv || exit 1; }
if [ ! -f venv/.installed ]; then
  echo "Installing packages (a few minutes, first time only)..."
  venv/bin/python -m pip install --upgrade pip && venv/bin/python -m pip install -r requirements.txt || exit 1
  echo done > venv/.installed
fi
[ -f .env ] || { [ -f .env.example ] && cp .env.example .env; }
venv/bin/python manage.py migrate --noinput || exit 1
venv/bin/python manage.py ensure_demo_user
echo; echo "MOODIFY: http://127.0.0.1:8000/   login: demo / demo1234"; echo
( sleep 4; (open http://127.0.0.1:8000/ || xdg-open http://127.0.0.1:8000/) >/dev/null 2>&1 ) &
venv/bin/python manage.py runserver 127.0.0.1:8000
