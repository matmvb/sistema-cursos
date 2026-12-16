"""Painel com indicadores reais de cadastros, matrículas e financeiro."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.finance import (
    competence_label,
    today_sao_paulo,
)
from app.core.formatting import format_cents_brl
from app.models import CourseClass, Enrollment, Payment, Student
from app.services import invoice_service


def _scalar(db: Session, statement) -> int:
    return int(db.scalar(statement) or 0)


def build_dashboard(db: Session, today: date | None = None) -> dict[str, Any]:
    reference = today or today_sao_paulo()
    month_start = reference.replace(day=1)
    from calendar import monthrange

    month_end = reference.replace(day=monthrange(reference.year, reference.month)[1])
    received_month = invoice_service.received_for_month(
        db, reference.year, reference.month
    )
    payments_month = _scalar(
        db,
        select(func.count())
        .select_from(Payment)
        .where(
            Payment.payment_date >= month_start,
            Payment.payment_date <= month_end,
        ),
    )
    total_students = _scalar(db, select(func.count()).select_from(Student))
    active_students = _scalar(
        db,
        select(func.count()).select_from(Student).where(Student.active.is_(True)),
    )
    active_classes = _scalar(
        db,
        select(func.count())
        .select_from(CourseClass)
        .where(CourseClass.active.is_(True)),
    )
    active_enrollments = _scalar(
        db,
        select(func.count())
        .select_from(Enrollment)
        .where(Enrollment.status == "active"),
    )
    totals = invoice_service.totals(db)
    pending_count = totals["pending_count"]
    open_count = totals["open_count"]

    months = invoice_service.monthly_chart(db, reference)
    for month in months:
        month["label"] = f"{month['month']:02d}/{month['year']}"
        month["received_label"] = format_cents_brl(month["received"])
        month["charged_label"] = format_cents_brl(month["charged"])

    upcoming = invoice_service.open_views(
        db, due_from=reference, limit=5, order="due"
    )
    recent = invoice_service.recent_views(db, limit=5)

    return {
        "generated_at": reference.strftime("%d/%m/%Y"),
        "kpis": [
            {
                "label": "Alunos cadastrados",
                "value": str(total_students),
                "hint": f"{active_students} ativos · {total_students - active_students} inativos",
                "icon": "users",
                "tone": "blue",
            },
            {
                "label": "Turmas ativas",
                "value": str(active_classes),
                "hint": "Turmas disponíveis para matrícula",
                "icon": "calendar",
                "tone": "violet",
            },
            {
                "label": "Matrículas ativas",
                "value": str(active_enrollments),
                "hint": "Alunos com matrícula em andamento",
                "icon": "clipboard",
                "tone": "green",
            },
            {
                "label": "Recebido no mês",
                "value": format_cents_brl(received_month),
                "hint": f"{payments_month} lançamento(s) no mês",
                "icon": "wallet",
                "tone": "amber",
            },
        ],
        "finance": [
            {
                "label": "Recebido no mês",
                "value": format_cents_brl(received_month),
                "hint": f"{payments_month} recebimento(s)",
                "tone": "success",
            },
            {
                "label": "Pendente (a vencer)",
                "value": format_cents_brl(totals["pending_cents"]),
                "hint": f"{pending_count} cobrança(s) em aberto",
                "tone": "warning",
            },
            {
                "label": "Vencido",
                "value": format_cents_brl(totals["overdue_cents"]),
                "hint": f"{totals['overdue_count']} cobrança(s) vencida(s)",
                "tone": "danger",
            },
        ],
        "months": months,
        "upcoming": upcoming,
        "recent": recent,
        "open_count": open_count,
        "current_competence": competence_label(
            f"{reference.year:04d}-{reference.month:02d}"
        ),
    }
