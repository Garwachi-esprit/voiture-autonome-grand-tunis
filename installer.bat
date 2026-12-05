@echo off
rem Installation en une fois (Windows) : environnement Python, dependances, fichier .env.
rem Usage : double-clic, ou "installer.bat --auto" (sans ouvrir le Bloc-notes a la fin).
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo.
echo === Voiture Autonome : installation ===
echo.

rem 1. Trouver Python 3.12 (lanceur "py" de python.org, sinon "python")
set "PY="
py -3.12 --version >nul 2>&1 && set "PY=py -3.12"
if not defined PY (
    python --version 2>nul | findstr /r /c:"Python 3\.12\." >nul && set "PY=python"
)
if not defined PY (
    echo [ERREUR] Python 3.12 introuvable.
    echo Installez-le depuis https://www.python.org/downloads/release/python-3126/
    echo en cochant "Add python.exe to PATH", puis relancez installer.bat.
    pause
    exit /b 1
)
echo [1/4] Python trouve : %PY%

rem 2. Environnement virtuel .venv
if not exist ".venv\Scripts\python.exe" (
    echo [2/4] Creation de l'environnement .venv ...
    %PY% -m venv .venv || goto :erreur
) else (
    echo [2/4] Environnement .venv deja present
)

rem 3. Dependances (torch en version CPU : bien plus leger)
echo [3/4] Installation des dependances (5 a 10 min la premiere fois) ...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet || goto :erreur
".venv\Scripts\python.exe" -m pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu --quiet || goto :erreur
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet || goto :erreur

rem 4. Fichier .env pour les cles d'API (jamais commite)
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo [4/4] Fichier .env cree : collez-y vos cles TomTom et OpenRouteService ^(voir README^).
    if /i not "%~1"=="--auto" start "" notepad ".env"
) else (
    echo [4/4] Fichier .env deja present
)

echo.
echo Installation terminee. Lancez maintenant lancer_serveur.bat
echo.
if /i not "%~1"=="--auto" pause
exit /b 0

:erreur
echo.
echo [ERREUR] L'installation a echoue (voir le message ci-dessus). Verifiez votre connexion Internet et relancez.
if /i not "%~1"=="--auto" pause
exit /b 1
