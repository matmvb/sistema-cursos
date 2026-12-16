@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0.."

echo === Preparacao do ambiente de desenvolvimento ===
echo.

where py >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv .venv 2>nul
)

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERRO] Python 3.12+ nao encontrado. Instale o Python e marque "Add to PATH".
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt

if errorlevel 1 (
    echo [ERRO] Falha ao instalar as dependencias.
    pause
    exit /b 1
)

echo.
echo Ambiente pronto. Use scripts\start.bat para iniciar.
pause
