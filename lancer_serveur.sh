#!/usr/bin/env bash
# Serveur : réseau OSM du Grand Tunis + ANN + agent D3QN résiduel, joignable depuis le téléphone (même Wi-Fi).
set -euo pipefail
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Lancez d'abord ./installer.sh"; exit 1; }
[ -f .env ] || { echo "Fichier .env absent : lancez ./installer.sh puis renseignez vos clés (voir README)"; exit 1; }
IP=$( (hostname -I 2>/dev/null || ipconfig getifaddr en0 2>/dev/null || true) | awk '{print $1}')
echo "Sur ce PC : http://localhost:5000"
[ -n "$IP" ] && echo "Adresse à saisir dans l'appli Android (Réglages > Serveur) : http://$IP:5000"
echo "Démarrage (30 s à 1 min)... Ctrl+C pour arrêter."
exec .venv/bin/python -m app.serveur --source osm --hote 0.0.0.0 --port 5000
