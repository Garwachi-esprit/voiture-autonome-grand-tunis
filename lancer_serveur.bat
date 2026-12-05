@echo off
rem Serveur : reseau OSM du Grand Tunis, ANN + agent D3QN residuel entraines, joignable depuis le telephone (Wi-Fi).
chcp 65001 >nul
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" if exist ".venv312\Scripts\python.exe" set "PY=.venv312\Scripts\python.exe"
if not exist "%PY%" (
    echo Environnement Python introuvable : lancez d'abord installer.bat
    pause
    exit /b 1
)
if not exist ".env" (
    echo Fichier .env absent : lancez installer.bat puis renseignez vos cles ^(voir README^).
    pause
    exit /b 1
)
echo.
echo Sur ce PC : http://localhost:5000
echo Adresse a saisir dans l'appli Android (Reglages ^> Serveur), port 5000 :
powershell -NoProfile -Command "$ip = Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias 'Wi-Fi*' -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1 -ExpandProperty IPAddress; if ($ip) { '   http://' + $ip + ':5000   (carte Wi-Fi)' } else { '   Wi-Fi introuvable : lancez ipconfig et prenez l''adresse IPv4 de votre connexion' }"
echo.
echo Demarrage du serveur (30 s a 1 min pour charger le reseau et les modeles)... Ctrl+C pour arreter.
echo Si Windows demande l'autorisation pour Python : cochez "Reseaux prives" puis Autoriser.
"%PY%" -m app.serveur --source osm --hote 0.0.0.0 --port 5000
pause
