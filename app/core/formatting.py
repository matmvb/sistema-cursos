"""Formatação de valores para a interface."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal


def format_bytes(value: int | float) -> str:
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}".replace(".", ",")
        size /= 1024
    return f"{value} B"


def _to_local(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone()


def format_date_br(value: date | datetime | None) -> str:
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return _to_local(value).strftime("%d/%m/%Y")
    return value.strftime("%d/%m/%Y")


def format_datetime_br(value: datetime | None) -> str:
    if value is None:
        return "—"
    return _to_local(value).strftime("%d/%m/%Y às %H:%M")


def format_brl(value: int | float | Decimal | None) -> str:
    """Formata um valor em reais no padrão brasileiro."""
    if value is None:
        return "—"
    formatted = f"{Decimal(str(value)):,.2f}"
    formatted = formatted.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return f"R$ {formatted}"


def format_cents_brl(value: int | None) -> str:
    """Formata centavos armazenados no banco como reais."""
    if value is None:
        return "—"
    return format_brl(Decimal(value) / 100)


def format_percent_value(value: Decimal | int | float | None) -> str:
    """Formata um percentual já calculado (33.3 → 33,3%)."""
    if value is None:
        return "—"
    text = f"{Decimal(str(value)):.1f}".replace(".", ",")
    return f"{text}%"
