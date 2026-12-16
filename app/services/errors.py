"""Erros de regra de negócio apresentáveis ao operador."""

from __future__ import annotations


class DomainError(Exception):
    """Falha esperada de validação/regra de negócio (mensagem amigável)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
