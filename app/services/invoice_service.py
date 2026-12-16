"""Cobranças: geração idempotente, consultas, saldos e situações derivadas."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from math import ceil
from typing import Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.concurrency import finance_lock
from app.core.enrollment import status_label as enrollment_status_label
from app.core.finance import (
    INVOICE_OVERDUE,
    INVOICE_PAID,
    INVOICE_PARTIAL,
    INVOICE_PENDING,
    INVOICE_STATUS_LABELS,
    INVOICE_STATUS_TONES,
    INVOICE_STATUSES,
    competence_label,
    due_date_for,
    invoice_balance,
    invoice_status,
    parse_competence,
    previous_months,
    today_sao_paulo,
)
from app.core.pagination import PER_PAGE, Page, normalize_page
from app.models import Enrollment, Invoice, Payment, PaymentReversal, Student
from app.services import audit_service
from app.services.errors import DomainError
from app.services.search import digits_contains, text_contains


@dataclass(frozen=True)
class InvoiceView:
    invoice: Invoice
    paid_cents: int
    balance_cents: int
    status: str
    status_label: str
    status_tone: str


@dataclass(frozen=True)
class GenerationPreview:
    competence: str
    eligible: list[dict[str, Any]] = field(default_factory=list)
    ignored: list[dict[str, Any]] = field(default_factory=list)
    total_cents: int = 0

    @property
    def count(self) -> int:
        return len(self.eligible)


@dataclass(frozen=True)
class GenerationResult:
    competence: str
    created: int
    total_cents: int
    ignored: list[dict[str, Any]]
    created_invoices: list[Invoice] = field(default_factory=list)


def paid_expression():
    """Soma de pagamentos menos estornos, correlacionada à cobrança."""
    payment_sum = (
        select(func.coalesce(func.sum(Payment.amount_cents), 0))
        .where(Payment.invoice_id == Invoice.id)
        .correlate(Invoice)
        .scalar_subquery()
    )
    reversal_sum = (
        select(func.coalesce(func.sum(PaymentReversal.amount_cents), 0))
        .join(Payment, PaymentReversal.payment_id == Payment.id)
        .where(Payment.invoice_id == Invoice.id)
        .correlate(Invoice)
        .scalar_subquery()
    )
    return payment_sum - reversal_sum


def make_view(invoice: Invoice, paid_cents: int, today: date | None = None) -> InvoiceView:
    paid = max(0, int(paid_cents))
    status = invoice_status(invoice.total_cents, paid, invoice.due_date, today)
    return InvoiceView(
        invoice=invoice,
        paid_cents=paid,
        balance_cents=invoice_balance(invoice.total_cents, paid),
        status=status,
        status_label=INVOICE_STATUS_LABELS[status],
        status_tone=INVOICE_STATUS_TONES[status],
    )


def status_conditions(status: str, paid, today: date) -> list[Any]:
    """Condições SQL equivalentes à regra central ``invoice_status``.

    A ordem da regra é paga → vencida → parcial → pendente. Este helper existe
    para que os filtros da listagem usem os mesmos critérios da classificação
    exibida, sem recriar a precedência em cada consulta.
    """
    if status == INVOICE_PAID:
        return [paid >= Invoice.total_cents]
    if status == INVOICE_OVERDUE:
        return [paid < Invoice.total_cents, Invoice.due_date < today]
    if status == INVOICE_PARTIAL:
        return [paid > 0, paid < Invoice.total_cents, Invoice.due_date >= today]
    if status == INVOICE_PENDING:
        return [paid <= 0, Invoice.due_date >= today]
    return []


def paid_for_invoice(db: Session, invoice_id: int) -> int:
    payment_total = int(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(
                Payment.invoice_id == invoice_id
            )
        )
        or 0
    )
    reversal_total = int(
        db.scalar(
            select(func.coalesce(func.sum(PaymentReversal.amount_cents), 0))
            .join(Payment, PaymentReversal.payment_id == Payment.id)
            .where(Payment.invoice_id == invoice_id)
        )
        or 0
    )
    return max(0, payment_total - reversal_total)


def get_invoice(db: Session, invoice_id: int) -> Invoice | None:
    statement = (
        select(Invoice)
        .where(Invoice.id == invoice_id)
        .options(
            selectinload(Invoice.student),
            selectinload(Invoice.enrollment).selectinload(Enrollment.course),
            selectinload(Invoice.enrollment).selectinload(Enrollment.class_group),
            selectinload(Invoice.payments).selectinload(Payment.reversals),
            selectinload(Invoice.payments).selectinload(Payment.receipt),
        )
    )
    return db.scalar(statement)


def view_for_invoice(
    db: Session, invoice: Invoice, today: date | None = None
) -> InvoiceView:
    return make_view(invoice, paid_for_invoice(db, invoice.id), today)


def list_invoices(
    db: Session,
    *,
    q: str = "",
    competence: str = "",
    status: str = "all",
    course_id: int | None = None,
    page: int | str | None = 1,
    per_page: int = PER_PAGE,
) -> Page:
    today = today_sao_paulo()
    paid = paid_expression()
    conditions: list[Any] = []

    term = (q or "").strip()
    if term:
        student_searches = [
            text_contains(Student.name, term),
            text_contains(Student.email, term),
        ]
        cpf = digits_contains(Student.cpf, term)
        if cpf is not None:
            student_searches.append(cpf)
        student_ids = select(Student.id).where(or_(*student_searches))
        conditions.append(Invoice.student_id.in_(student_ids))

    if competence:
        try:
            year, month = parse_competence(competence)
        except ValueError as exc:
            raise DomainError(str(exc)) from exc
        conditions.append(Invoice.competence == f"{year:04d}-{month:02d}")

    if course_id is not None:
        conditions.append(
            Invoice.enrollment_id.in_(
                select(Enrollment.id).where(Enrollment.course_id == course_id)
            )
        )

    if status in INVOICE_STATUSES:
        conditions.extend(status_conditions(status, paid, today))

    total = int(
        db.scalar(select(func.count()).select_from(Invoice).where(*conditions)) or 0
    )
    pages = max(1, ceil(total / per_page))
    current = min(normalize_page(page), pages)
    statement = (
        select(Invoice, paid)
        .where(*conditions)
        .options(selectinload(Invoice.student))
        .order_by(Invoice.competence.desc(), Invoice.due_date.desc(), Invoice.id.desc())
        .offset((current - 1) * per_page)
        .limit(per_page)
    )
    rows = db.execute(statement).all()
    items = [make_view(invoice, paid_cents, today) for invoice, paid_cents in rows]
    return Page(
        items=items,
        total=total,
        page=current,
        per_page=per_page,
        pages=pages,
    )


def totals(
    db: Session,
    *,
    competence: str = "",
    course_id: int | None = None,
    q: str = "",
) -> dict[str, int]:
    today = today_sao_paulo()
    paid = paid_expression()
    conditions: list[Any] = []
    term = (q or "").strip()
    if term:
        searches = [text_contains(Student.name, term), text_contains(Student.email, term)]
        cpf = digits_contains(Student.cpf, term)
        if cpf is not None:
            searches.append(cpf)
        conditions.append(
            Invoice.student_id.in_(select(Student.id).where(or_(*searches)))
        )
    if competence:
        try:
            year, month = parse_competence(competence)
        except ValueError as exc:
            raise DomainError(str(exc)) from exc
        conditions.append(Invoice.competence == f"{year:04d}-{month:02d}")
    if course_id is not None:
        conditions.append(
            Invoice.enrollment_id.in_(
                select(Enrollment.id).where(Enrollment.course_id == course_id)
            )
        )

    rows = db.execute(select(Invoice, paid).where(*conditions)).all()
    charged = sum(invoice.total_cents for invoice, _ in rows)
    received = sum(max(0, int(value)) for _, value in rows)
    pending = sum(
        invoice_balance(invoice.total_cents, int(value))
        for invoice, value in rows
        if invoice.due_date >= today
    )
    overdue = sum(
        invoice_balance(invoice.total_cents, int(value))
        for invoice, value in rows
        if invoice.due_date < today
    )
    overdue_count = sum(
        1
        for invoice, value in rows
        if invoice.due_date < today
        and invoice_balance(invoice.total_cents, int(value)) > 0
    )
    pending_count = sum(
        1
        for invoice, value in rows
        if invoice.due_date >= today
        and invoice_balance(invoice.total_cents, int(value)) > 0
    )
    open_count = sum(
        1
        for invoice, value in rows
        if invoice_balance(invoice.total_cents, int(value)) > 0
    )
    return {
        "charged_cents": charged,
        "received_cents": received,
        "pending_cents": pending,
        "overdue_cents": overdue,
        "overdue_count": overdue_count,
        "pending_count": pending_count,
        "open_count": open_count,
        "count": len(rows),
    }


def received_between(db: Session, start: date, end: date) -> int:
    payments = int(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(
                Payment.payment_date >= start,
                Payment.payment_date <= end,
            )
        )
        or 0
    )
    reversals = int(
        db.scalar(
            select(func.coalesce(func.sum(PaymentReversal.amount_cents), 0))
            .join(Payment, PaymentReversal.payment_id == Payment.id)
            .where(
                Payment.payment_date >= start,
                Payment.payment_date <= end,
            )
        )
        or 0
    )
    return payments - reversals


def received_for_month(db: Session, year: int, month: int) -> int:
    from calendar import monthrange

    last = monthrange(year, month)[1]
    return received_between(db, date(year, month, 1), date(year, month, last))


def charged_for_month(db: Session, year: int, month: int) -> int:
    competence = f"{year:04d}-{month:02d}"
    return int(
        db.scalar(
            select(func.coalesce(func.sum(Invoice.total_cents), 0)).where(
                Invoice.competence == competence
            )
        )
        or 0
    )


def open_views(
    db: Session,
    *,
    due_from: date | None = None,
    due_to: date | None = None,
    limit: int | None = None,
    order: str = "due",
) -> list[InvoiceView]:
    today = today_sao_paulo()
    paid = paid_expression()
    conditions: list[Any] = [paid < Invoice.total_cents]
    if due_from is not None:
        conditions.append(Invoice.due_date >= due_from)
    if due_to is not None:
        conditions.append(Invoice.due_date <= due_to)
    statement = (
        select(Invoice, paid)
        .where(*conditions)
        .options(
            selectinload(Invoice.student),
            selectinload(Invoice.enrollment).selectinload(Enrollment.course),
        )
        .order_by(Invoice.due_date.asc(), Invoice.id.asc())
    )
    if order == "due_desc":
        statement = statement.order_by(Invoice.due_date.desc(), Invoice.id.desc())
    if limit:
        statement = statement.limit(limit)
    rows = db.execute(statement).all()
    return [make_view(invoice, value, today) for invoice, value in rows]


def recent_views(db: Session, limit: int = 5) -> list[dict[str, Any]]:
    from app.models import Receipt

    statement = (
        select(Payment, Invoice, Student, Receipt)
        .join(Invoice, Payment.invoice_id == Invoice.id)
        .join(Student, Invoice.student_id == Student.id)
        .outerjoin(Receipt, Receipt.payment_id == Payment.id)
        .order_by(Payment.payment_date.desc(), Payment.id.desc())
        .limit(limit)
    )
    rows = db.execute(statement).all()
    result: list[dict[str, Any]] = []
    for payment, invoice, student, receipt in rows:
        reversal_total = int(
            db.scalar(
                select(func.coalesce(func.sum(PaymentReversal.amount_cents), 0)).where(
                    PaymentReversal.payment_id == payment.id
                )
            )
            or 0
        )
        net = payment.amount_cents - reversal_total
        result.append(
            {
                "payment": payment,
                "invoice": invoice,
                "student": student,
                "receipt": receipt,
                "net_cents": net,
                "reversed": net <= 0,
            }
        )
    return result


def monthly_chart(db: Session, today: date | None = None) -> list[dict[str, Any]]:
    reference = today or today_sao_paulo()
    periods = previous_months(reference, 6)
    raw = [
        {
            "year": year,
            "month": month,
            "label": f"{month:02d}/{year}",
            "received": received_for_month(db, year, month),
            "charged": charged_for_month(db, year, month),
        }
        for year, month in periods
    ]
    peak = max([max(item["received"], item["charged"]) for item in raw] + [1])
    for item in raw:
        item["received_height"] = int(item["received"] * 100 / peak)
        item["charged_height"] = int(item["charged"] * 100 / peak)
    return raw


def generation_enrollments(db: Session) -> list[Enrollment]:
    return list(
        db.scalars(
            select(Enrollment)
            .options(
                selectinload(Enrollment.student),
                selectinload(Enrollment.course),
            )
            .order_by(Enrollment.student_id, Enrollment.id)
        )
    )


def generation_preview(
    db: Session,
    competence: str,
    enrollment_ids: list[int] | None = None,
    today: date | None = None,
) -> GenerationPreview:
    try:
        year, month = parse_competence(competence)
    except ValueError as exc:
        raise DomainError(str(exc)) from exc
    competence_key = f"{year:04d}-{month:02d}"
    if enrollment_ids is not None and not enrollment_ids:
        return GenerationPreview(competence=competence_key)

    statement = select(Enrollment).options(
        selectinload(Enrollment.student),
        selectinload(Enrollment.course),
    )
    if enrollment_ids:
        statement = statement.where(Enrollment.id.in_(enrollment_ids))
    enrollments = list(db.scalars(statement))
    existing = set(
        db.scalars(
            select(Invoice.enrollment_id).where(Invoice.competence == competence_key)
        )
    )

    eligible: list[dict[str, Any]] = []
    ignored: list[dict[str, Any]] = []
    total_cents = 0
    for enrollment in enrollments:
        reason = None
        if enrollment.status != "active":
            reason = f"Matrícula {enrollment_status_label(enrollment.status).lower()} não gera cobrança."
        elif (enrollment.start_date.year, enrollment.start_date.month) > (year, month):
            reason = "Início da matrícula posterior à competência."
        elif enrollment.id in existing:
            reason = "Cobrança já gerada para esta competência."
        if reason:
            ignored.append({"enrollment": enrollment, "reason": reason})
            continue
        due = due_date_for(competence_key, enrollment.due_day)
        total_cents += enrollment.final_value_cents
        eligible.append(
            {
                "enrollment": enrollment,
                "student": enrollment.student,
                "course": enrollment.course,
                "due_date": due,
                "original_value_cents": enrollment.contracted_value_cents,
                "discount_type": enrollment.discount_type,
                "discount_percent_bp": enrollment.discount_percent_bp,
                "discount_cents": enrollment.discount_cents,
                "total_cents": enrollment.final_value_cents,
            }
        )
    return GenerationPreview(
        competence=competence_key,
        eligible=eligible,
        ignored=ignored,
        total_cents=total_cents,
    )


def generate_invoices(
    db: Session,
    competence: str,
    enrollment_ids: list[int] | None,
    ip_address: str | None,
) -> GenerationResult:
    with finance_lock:
        try:
            db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
            preview = generation_preview(db, competence, enrollment_ids)
            created_ids: list[int] = []
            created_invoices: list[Invoice] = []
            for item in preview.eligible:
                enrollment = item["enrollment"]
                invoice = Invoice(
                    enrollment_id=enrollment.id,
                    student_id=enrollment.student_id,
                    competence=preview.competence,
                    description=(
                        f"Mensalidade {competence_label(preview.competence)} - "
                        f"{enrollment.course.name}"
                    ),
                    original_value_cents=item["original_value_cents"],
                    discount_type=item["discount_type"],
                    discount_percent_bp=item["discount_percent_bp"],
                    discount_cents=item["discount_cents"],
                    total_cents=item["total_cents"],
                    due_date=item["due_date"],
                )
                db.add(invoice)
                db.flush()
                created_ids.append(invoice.id)
                created_invoices.append(invoice)

            if created_ids:
                audit_service.record(
                    db,
                    action="invoice.generate",
                    entity="invoice",
                    details={
                        "competence": preview.competence,
                        "created": len(created_ids),
                        "invoice_ids": created_ids,
                        "total_cents": preview.total_cents,
                    },
                    ip_address=ip_address,
                    commit=False,
                )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise DomainError(
                "A geração encontrou uma cobrança concorrente para a mesma "
                "competência. Atualize a prévia e tente novamente."
            ) from exc
        except Exception:
            db.rollback()
            raise
    return GenerationResult(
        competence=preview.competence,
        created=len(created_ids),
        total_cents=preview.total_cents,
        ignored=preview.ignored,
        created_invoices=created_invoices,
    )
