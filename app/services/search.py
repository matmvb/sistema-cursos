"""Filtros comuns de busca e situação."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func

from app.schemas.common import only_digits


def text_contains(column: Any, term: str) -> Any:
    return func.lower(column).contains(term.lower(), autoescape=True)


def digits_contains(column: Any, term: str) -> Any | None:
    digits = only_digits(term)
    if not digits:
        return None
    return column.contains(digits)


def status_filter(column: Any, status: str | None) -> Any | None:
    if status == "active":
        return column.is_(True)
    if status == "inactive":
        return column.is_(False)
    return None
