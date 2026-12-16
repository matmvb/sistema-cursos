"""Constantes e cálculos do módulo financeiro, sem floats."""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

SAO_PAULO = ZoneInfo("America/Sao_Paulo")

PAYMENT_METHODS = {
    "pix": "Pix",
    "cash": "Dinheiro",
    "debit": "Cartão de débito",
    "credit": "Cartão de crédito",
    "transfer": "Transferência bancária",
    "other": "Outros",
}

INVOICE_PENDING = "pending"
INVOICE_OVERDUE = "overdue"
INVOICE_PARTIAL = "partial"
INVOICE_PAID = "paid"

INVOICE_STATUSES = (INVOICE_PENDING, INVOICE_OVERDUE, INVOICE_PARTIAL, INVOICE_PAID)
INVOICE_STATUS_LABELS = {
    INVOICE_PENDING: "Pendente",
    INVOICE_OVERDUE: "Vencida",
    INVOICE_PARTIAL: "Parcial",
    INVOICE_PAID: "Paga",
}
INVOICE_STATUS_TONES = {
    INVOICE_PENDING: "warning",
    INVOICE_OVERDUE: "danger",
    INVOICE_PARTIAL: "info",
    INVOICE_PAID: "success",
}

MONTHS_PT = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]

COMPETENCE_RE = re.compile(r"^(\d{4})-(\d{2})$")


def today_sao_paulo() -> date:
    """Data local do servidor no fuso America/Sao_Paulo."""
    return datetime.now(SAO_PAULO).date()


def parse_competence(value: str | None) -> tuple[int, int]:
    """Aceita ``2027-01`` ou ``01/2027`` e devolve (ano, mês)."""
    raw = (value or "").strip()
    match = COMPETENCE_RE.match(raw)
    if not match and "/" in raw:
        parts = raw.split("/")
        if len(parts) == 2 and len(parts[0]) == 2 and len(parts[1]) == 4:
            raw = f"{parts[1]}-{parts[0]}"
            match = COMPETENCE_RE.match(raw)
    if not match:
        raise ValueError("Competência inválida. Use o formato MM/AAAA.")
    year, month = int(match.group(1)), int(match.group(2))
    if year < 1900 or year > 2200 or not 1 <= month <= 12:
        raise ValueError("Competência inválida. Use o formato MM/AAAA.")
    return year, month


def competence_text(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def competence_from_date(value: date) -> str:
    return competence_text(value.year, value.month)


def competence_label(competence: str) -> str:
    try:
        year, month = parse_competence(competence)
    except ValueError:
        return competence
    return f"{month:02d}/{year:04d}"


def competence_long_label(competence: str) -> str:
    try:
        year, month = parse_competence(competence)
    except ValueError:
        return competence
    return f"{MONTHS_PT[month - 1].capitalize()} de {year}"


def month_last_day(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def due_date_for(competence: str, due_day: int) -> date:
    year, month = parse_competence(competence)
    day = min(max(1, due_day), month_last_day(year, month))
    return date(year, month, day)


def previous_months(today: date, count: int = 6) -> list[tuple[int, int]]:
    result: list[tuple[int, int]] = []
    year, month = today.year, today.month
    for offset in range(count - 1, -1, -1):
        m = month - offset
        y = year
        while m <= 0:
            m += 12
            y -= 1
        result.append((y, m))
    return result


def invoice_status(total_cents: int, paid_cents: int, due_date: date, today: date | None = None) -> str:
    """Situação derivada; vencida tem prioridade sobre parcial."""
    reference = today or today_sao_paulo()
    balance = total_cents - paid_cents
    if balance <= 0:
        return INVOICE_PAID
    if due_date < reference:
        return INVOICE_OVERDUE
    if paid_cents > 0:
        return INVOICE_PARTIAL
    return INVOICE_PENDING


def invoice_balance(total_cents: int, paid_cents: int) -> int:
    return max(0, total_cents - paid_cents)


def payment_method_label(method: str) -> str:
    return PAYMENT_METHODS.get(method, method)
