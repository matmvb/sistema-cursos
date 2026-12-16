@echo off
setlocal
chcp 65001 >nul
echo === Diagnostico do Sistema de Gestao de Cursos ===
echo.
"%~dp0..\SistemaCursos.exe" --check
echo.
"%~dp0..\SistemaCursos.exe" --urls
echo.
pause
