@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
    echo [ERRO] Ambiente virtual nao encontrado. Execute scripts\setup_dev.bat.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" scripts\diagnose.py %*
set EXITCODE=%ERRORLEVEL%
echo.
if %EXITCODE% neq 0 (
    echo Diagnostico encontrou falhas. Verifique as mensagens acima.
) else (
    echo Diagnostico concluido sem falhas.
)
pause
exit /b %EXITCODE%
