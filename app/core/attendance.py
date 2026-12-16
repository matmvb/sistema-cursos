"""Constantes e cálculos de frequência."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

SESSION_SCHEDULED = "scheduled"
SESSION_HELD = "held"
SESSION_CANCELLED = "cancelled"

SESSION_STATUSES = (SESSION_SCHEDULED, SESSION_HELD, SESSION_CANCELLED)
SESSION_STATUS_LABELS = {
    SESSION_SCHEDULED: "Agendada",
    SESSION_HELD: "Realizada",
    SESSION_CANCELLED: "Cancelada",
}
SESSION_STATUS_TONES = {
    SESSION_SCHEDULED: "info",
    SESSION_HELD: "success",
    SESSION_CANCELLED: "neutral",
}

ATTENDANCE_PRESENT = "present"
ATTENDANCE_ABSENT = "absent"
ATTENDANCE_JUSTIFIED = "justified"

ATTENDANCE_STATUSES = (ATTENDANCE_PRESENT, ATTENDANCE_ABSENT, ATTENDANCE_JUSTIFIED)
ATTENDANCE_LABELS = {
    ATTENDANCE_PRESENT: "Presente",
    ATTENDANCE_ABSENT: "Falta",
    ATTENDANCE_JUSTIFIED: "Falta justificada",
}
ATTENDANCE_TONES = {
    ATTENDANCE_PRESENT: "success",
    ATTENDANCE_ABSENT: "danger",
    ATTENDANCE_JUSTIFIED: "warning",
}


def attendance_percent(present: int, total: int) -> Decimal | None:
    if total <= 0:
        return None
    return (Decimal(present) * 100 / Decimal(total)).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )


def attendance_percent_text(present: int, total: int) -> str:
    value = attendance_percent(present, total)
    if value is None:
        return "—"
    return f"{value}".replace(".", ",") + "%"


def session_status_label(value: str) -> str:
    return SESSION_STATUS_LABELS.get(value, value)


def attendance_status_label(value: str) -> str:
    return ATTENDANCE_LABELS.get(value, value)
