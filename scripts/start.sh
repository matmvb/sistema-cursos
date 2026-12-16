#!/usr/bin/env bash
# Ambiente de desenvolvimento Linux/macOS.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -x ".venv/bin/python" ]; then
  echo "[ERRO] Ambiente virtual não encontrado. Crie com: python3 -m venv .venv"
  exit 1
fi

echo "Iniciando o Sistema de Gestão de Cursos (uso local)..."
exec .venv/bin/python run.py
