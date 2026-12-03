@echo off
rem Serveur pour l'application mobile : reseau OSM, ANN + agent D3QN residuel entraines, joignable en Wi-Fi.
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv312\Scripts\python.exe" (
    echo Environnement .venv312 introuvable dans %CD%
    pause
    exit /b 1
)
echo.
echo Adresse(s) a saisir dans l'appli (Reglages ^> Serveur), port 5000 :
powershell -NoProfile -Command "$ip = Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias 'Wi-Fi*' -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1 -ExpandProperty IPAddress; if ($ip) { '   http://' + $ip + ':5000   (carte Wi-Fi)' } else { '   Wi-Fi introuvable : lancez ipconfig et prenez l''adresse IPv4 de votre connexion' }"
echo.
echo Demarrage du serveur (30 s a 1 min pour charger le reseau et les modeles)... Ctrl+C pour arreter.
".venv312\Scripts\python.exe" -m app.serveur --source osm --hote 0.0.0.0 --port 5000
pause
