#!/bin/bash
set -e
cd "$(dirname "$0")"
PY="/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12"
if [ ! -x "$PY" ]; then
  echo "Installez d'abord Python 3.12 pour macOS depuis python.org (voir LISEZ-MOI.txt)."
  open "https://www.python.org/downloads/release/python-31210/"
  read -r -p "Appuyez sur Entrée pour fermer."
  exit 1
fi
ENV="$HOME/Library/Application Support/VIGIE/python312"
if [ ! -x "$ENV/bin/python" ]; then
  mkdir -p "$(dirname "$ENV")"
  "$PY" -m venv "$ENV"
fi
if [ ! -f "$ENV/.vigie-v1-ready" ]; then
  echo "Première installation : téléchargement des composants. Patientez…"
  "$ENV/bin/python" -m pip install --only-binary=:all: --disable-pip-version-check -r requirements.txt
  touch "$ENV/.vigie-v1-ready"
fi
"$ENV/bin/python" vigie.py
