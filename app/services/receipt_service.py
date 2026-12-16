"""Recibos: sequência, snapshots, cancelamento e PDF."""

from __future__ import annotations

import html
import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.concurrency import finance_lock
from app.core.finance import competence_label, payment_method_label
from app.core.formatting import format_cents_brl, format_date_br, format_datetime_br
from app.core.pagination import PER_PAGE, Page, paginate
from app.models import (
    Guardian,
    Invoice,
    Payment,
    Receipt,
    ReceiptSequence,
    Student,
    StudentGuardian,
)
from app.models.foundation import utcnow
from app.schemas.common import format_cpf
from app.services import audit_service
from app.services.errors import DomainError
from app.services.institution_service import institution_snapshot
from app.services.search import text_contains


def _next_number(db: Session) -> int:
    sequence = db.get(ReceiptSequence, 1)
    if sequence is None:
        sequence = ReceiptSequence(id=1, last_number=0)
        db.add(sequence)
        db.flush()
    sequence.last_number += 1
    db.flush()
    return sequence.last_number


def _financial_guardian(db: Session, student_id: int) -> Guardian | None:
    statement = (
        select(Guardian)
        .join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
        .where(
            StudentGuardian.student_id == student_id,
            StudentGuardian.is_financial.is_(True),
        )
    )
    return db.scalar(statement)


def issue_receipt(
    db: Session, payment: Payment, invoice: Invoice, ip_address: str | None
) -> Receipt:
    """Cria o recibo do pagamento dentro da transação financeira corrente."""
    student = db.get(Student, invoice.student_id)
    if student is None:
        raise DomainError("Aluno da cobrança não encontrado.")
    guardian = _financial_guardian(db, student.id)
    institution = institution_snapshot(db)
    receipt = Receipt(
        number=_next_number(db),
        payment_id=payment.id,
        invoice_id=invoice.id,
        institution_name=institution["institution_name"] or "Instituição",
        institution_document=institution["institution_document"],
        institution_address=institution["institution_address"],
        institution_phone=institution["institution_phone"],
        institution_email=institution["institution_email"],
        student_name=student.name,
        guardian_name=guardian.name if guardian else None,
        guardian_cpf=guardian.cpf if guardian else None,
        invoice_competence=invoice.competence,
        description=invoice.description,
        amount_cents=payment.amount_cents,
        payment_date=payment.payment_date,
        payment_method=payment.method,
    )
    db.add(receipt)
    db.flush()
    payment.receipt = receipt
    audit_service.record(
        db,
        action="receipt.issue",
        entity="receipt",
        entity_id=str(receipt.id),
        details={"number": receipt.number, "payment_id": payment.id},
        ip_address=ip_address,
        commit=False,
    )
    return receipt


def get_receipt(db: Session, receipt_id: int) -> Receipt | None:
    statement = (
        select(Receipt)
        .where(Receipt.id == receipt_id)
        .options(
            selectinload(Receipt.payment),
            selectinload(Receipt.invoice),
        )
    )
    return db.scalar(statement)


def list_receipts(
    db: Session,
    *,
    q: str = "",
    status: str = "all",
    page: int | str | None = 1,
) -> Page:
    conditions = []
    term = (q or "").strip()
    if term:
        searches = [
            text_contains(Receipt.student_name, term),
            text_contains(Receipt.guardian_name, term),
        ]
        digits = "".join(char for char in term if char.isdigit())
        if digits:
            searches.append(Receipt.number == int(digits))
        conditions.append(or_(*searches))
    if status == "valid":
        conditions.append(Receipt.cancelled_at.is_(None))
    elif status == "cancelled":
        conditions.append(Receipt.cancelled_at.is_not(None))
    return paginate(
        db,
        Receipt,
        conditions,
        (Receipt.number.desc(),),
        page,
        PER_PAGE,
    )


def _cancel_locked(
    db: Session,
    receipt: Receipt,
    reason: str,
    ip_address: str | None,
) -> None:
    if receipt.cancelled_at is not None:
        raise DomainError("Este recibo já foi cancelado.")
    receipt.cancelled_at = utcnow()
    receipt.cancellation_reason = reason
    receipt.cancelled_by = "local"
    receipt.cancelled_ip = ip_address
    audit_service.record(
        db,
        action="receipt.cancel",
        entity="receipt",
        entity_id=str(receipt.id),
        details={"number": receipt.number, "reason": reason},
        ip_address=ip_address,
        commit=False,
    )


def cancel_receipt(
    db: Session, receipt_id: int, reason: str, ip_address: str | None
) -> Receipt:
    with finance_lock:
        try:
            db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
            receipt = db.get(Receipt, receipt_id)
            if receipt is None:
                raise DomainError("Recibo não encontrado.")
            _cancel_locked(db, receipt, reason, ip_address)
            db.commit()
        except Exception:
            db.rollback()
            raise
    return receipt


def cancel_receipt_for_reversal(
    db: Session, receipt: Receipt | None, reason: str, ip_address: str | None
) -> None:
    if receipt is not None and receipt.cancelled_at is None:
        _cancel_locked(db, receipt, reason, ip_address)


def receipt_status(receipt: Receipt) -> tuple[str, str]:
    if receipt.cancelled_at is not None:
        return "Cancelado", "danger"
    return "Válido", "success"


def build_receipt_pdf(receipt: Receipt) -> bytes:
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Recibo {receipt.number:06d}",
        author=receipt.institution_name,
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "ReceiptTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        textColor=colors.HexColor("#111827"),
    )
    small = ParagraphStyle(
        "ReceiptSmall",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#475569"),
    )
    body = ParagraphStyle(
        "ReceiptBody",
        parent=styles["Normal"],
        fontSize=10.5,
        leading=15,
        textColor=colors.HexColor("#111827"),
    )
    heading = ParagraphStyle(
        "ReceiptHeading",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#111827"),
    )
    cancelled = ParagraphStyle(
        "ReceiptCancelled",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        textColor=colors.HexColor("#b91c1c"),
    )

    story: list[Any] = []
    story.append(Paragraph(html.escape(receipt.institution_name), title))
    contact_lines = []
    if receipt.institution_document:
        contact_lines.append(f"CNPJ/CPF: {html.escape(receipt.institution_document)}")
    if receipt.institution_address:
        contact_lines.append(html.escape(receipt.institution_address))
    contact = " · ".join(contact_lines)
    if contact:
        story.append(Paragraph(contact, small))
    contact2 = []
    if receipt.institution_phone:
        contact2.append(f"Telefone: {html.escape(receipt.institution_phone)}")
    if receipt.institution_email:
        contact2.append(f"E-mail: {html.escape(receipt.institution_email)}")
    if contact2:
        story.append(Paragraph(" · ".join(contact2), small))
    story.append(Spacer(1, 6 * mm))
    story.append(HRFlowable(width="100%", color=colors.HexColor("#cbd5e1")))
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph("RECIBO DE PAGAMENTO", heading))
    story.append(Paragraph(f"Recibo nº {receipt.number:06d}", body))
    story.append(Spacer(1, 5 * mm))
    story.append(
        Paragraph(
            f"Recebemos de {html.escape(receipt.student_name)} a importância de "
            f"<b>{format_cents_brl(receipt.amount_cents)}</b>.",
            body,
        )
    )
    story.append(Spacer(1, 4 * mm))

    data = [
        ["Aluno", receipt.student_name],
        ["Responsável financeiro", receipt.guardian_name or "Não informado"],
        [
            "CPF do responsável",
            _format_cpf(receipt.guardian_cpf),
        ],
        ["Cobrança", f"Competência {competence_label(receipt.invoice_competence)}"],
        ["Descrição", receipt.description],
        ["Forma de pagamento", payment_method_label(receipt.payment_method)],
        ["Data do pagamento", format_date_br(receipt.payment_date)],
        ["Valor recebido", format_cents_brl(receipt.amount_cents)],
    ]
    table = Table(data, colWidths=[55 * mm, 105 * mm])
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#475569")),
                ("TEXTCOLOR", (1, 0), (1, -1), colors.HexColor("#111827")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor("#e2e8f0")),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 6 * mm))

    if receipt.cancelled_at is not None:
        story.append(Paragraph("RECIBO CANCELADO", cancelled))
        story.append(
            Paragraph(
                "Motivo: "
                + html.escape(receipt.cancellation_reason or "Não informado"),
                body,
            )
        )
        story.append(
            Paragraph(
                "Cancelado em " + format_datetime_br(receipt.cancelled_at),
                small,
            )
        )
        story.append(Spacer(1, 4 * mm))

    story.append(
        Paragraph(
            "Emitido em " + format_datetime_br(receipt.issued_at),
            small,
        )
    )
    story.append(Spacer(1, 14 * mm))
    story.append(HRFlowable(width="60%", color=colors.HexColor("#94a3b8")))
    story.append(Paragraph("Assinatura da instituição", small))

    document.build(story)
    return buffer.getvalue()


def _format_cpf(value: str | None) -> str:
    return format_cpf(value)
