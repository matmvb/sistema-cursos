@echo off
setlocal
chcp 65001 >nul
set DATA_DIR=%PROGRAMDATA%\SistemaCursos

echo ============================================================
echo  REMOCAO PERMANENTE DOS DADOS DO SISTEMA DE CURSOS
echo ============================================================
echo.
echo Isto apagara:
echo   - banco de dados
echo   - backups automaticos e manuais
echo   - historico, logs, configuracoes e chave de sessao
echo.
echo Pasta: %DATA_DIR%
echo.
echo Esta acao NAO pode ser desfeita pela interface.
echo Se precisar guardar os dados, copie a pasta acima antes de continuar.
echo.
set /p CONFIRM=Digite APAGAR para confirmar: 
if /I not "%CONFIRM%"=="APAGAR" (
    echo Operacao cancelada. Nenhum dado foi removido.
    pause
    exit /b 1
)
if exist "%DATA_DIR%" (
    rmdir /s /q "%DATA_DIR%"
    if errorlevel 1 (
        echo [ERRO] Nao foi possivel remover a pasta. Feche o servidor e tente novamente.
        pause
        exit /b 1
    )
)
echo Dados removidos.
pause
