#!/usr/bin/env bash
# Installation en une fois (Linux / macOS) : environnement Python, dépendances, fichier .env.
set -euo pipefail
cd "$(dirname "$0")"

PY=""
for c in python3.12 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)'; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "[ERREUR] Python 3.12 introuvable (https://www.python.org/downloads/ ou : sudo apt install python3.12 python3.12-venv)"
  exit 1
fi
echo "[1/4] Python trouvé : $PY"

[ -x .venv/bin/python ] || { echo "[2/4] Création de .venv ..."; "$PY" -m venv .venv; }
echo "[3/4] Installation des dépendances (5 à 10 min la première fois) ..."
.venv/bin/python -m pip install --upgrade pip --quiet
if [ "$(uname)" = "Darwin" ]; then
  .venv/bin/python -m pip install torch==2.15.0 --quiet
else
  .venv/bin/python -m pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu --quiet
fi
.venv/bin/python -m pip install -r requirements.txt --quiet

if [ ! -f .env ]; then
  cp .env.example .env
  echo "[4/4] Fichier .env créé : ouvrez-le et collez vos clés TomTom et OpenRouteService (voir README)."
else
  echo "[4/4] Fichier .env déjà présent"
fi
echo "Installation terminée. Lancez : ./lancer_serveur.sh"
