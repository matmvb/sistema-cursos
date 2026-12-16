@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
    echo [ERRO] Ambiente virtual nao encontrado.
    echo Execute scripts\setup_dev.bat primeiro.
    pause
    exit /b 1
)

echo Iniciando o Sistema de Gestao de Cursos ( uso local )...
echo Pressione Ctrl+C para encerrar.
echo.
".venv\Scripts\python.exe" run.py

if errorlevel 1 (
    echo.
    echo [ERRO] O servidor foi encerrado com erro. Consulte os logs em data\logs\app.log.
    pause
)
