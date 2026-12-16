"""Pagamentos, saldos e estornos."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.concurrency import finance_lock
from app.core.finance import today_sao_paulo
from app.core.formatting import format_cents_brl
from app.models import Invoice, Payment, PaymentReversal, Receipt
from app.schemas.finance import PaymentForm
from app.services import audit_service, invoice_service, receipt_service
from app.services.errors import DomainError


@dataclass(frozen=True)
class PaymentRow:
    payment: Payment
    net_cents: int
    reversed: bool
    receipt: Receipt | None


def _reversal_total(db: Session, payment_id: int) -> int:
    return int(
        db.scalar(
            select(func.coalesce(func.sum(PaymentReversal.amount_cents), 0)).where(
                PaymentReversal.payment_id == payment_id
            )
        )
        or 0
    )


def payment_net(db: Session, payment: Payment) -> int:
    return max(0, payment.amount_cents - _reversal_total(db, payment.id))


def register_payment(
    db: Session,
    invoice_id: int,
    data: PaymentForm,
    ip_address: str | None,
) -> Payment:
    today = today_sao_paulo()
    if data.payment_date > today:
        raise DomainError("A data do pagamento não pode estar no futuro.")

    with finance_lock:
        try:
            db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
            invoice = db.get(Invoice, invoice_id)
            if invoice is None:
                raise DomainError("Cobrança não encontrada.")

            paid = invoice_service.paid_for_invoice(db, invoice.id)
            balance = max(0, invoice.total_cents - paid)
            if balance <= 0:
                raise DomainError("Esta cobrança já está quitada.")
            if data.amount_cents > balance:
                raise DomainError(
                    f"O valor informado ({format_cents_brl(data.amount_cents)}) "
                    f"supera o saldo devedor ({format_cents_brl(balance)})."
                )

            payment = Payment(
                invoice_id=invoice.id,
                amount_cents=data.amount_cents,
                payment_date=data.payment_date,
                method=data.method,
                notes=data.notes,
                actor="local",
                ip_address=ip_address,
            )
            db.add(payment)
            db.flush()
            receipt = receipt_service.issue_receipt(db, payment, invoice, ip_address)

            audit_service.record(
                db,
                action="payment.create",
                entity="payment",
                entity_id=str(payment.id),
                details={
                    "invoice_id": invoice.id,
                    "amount_cents": payment.amount_cents,
                    "method": payment.method,
                    "receipt_number": receipt.number,
                },
                ip_address=ip_address,
                commit=False,
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise DomainError(
                "Não foi possível registrar o pagamento por conflito de dados."
            ) from exc
        except Exception:
            db.rollback()
            raise
    return payment


def reverse_payment(
    db: Session, payment_id: int, reason: str, ip_address: str | None
) -> PaymentReversal:
    with finance_lock:
        try:
            db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
            payment = db.get(Payment, payment_id)
            if payment is None:
                raise DomainError("Pagamento não encontrado.")

            existing = db.scalar(
                select(PaymentReversal).where(PaymentReversal.payment_id == payment.id)
            )
            if existing is not None:
                raise DomainError("Este pagamento já foi estornado.")

            reversal = PaymentReversal(
                payment_id=payment.id,
                amount_cents=payment.amount_cents,
                reversal_date=today_sao_paulo(),
                reason=reason,
                actor="local",
                ip_address=ip_address,
            )
            db.add(reversal)
            db.flush()

            receipt = db.scalar(
                select(Receipt).where(Receipt.payment_id == payment.id)
            )
            receipt_service.cancel_receipt_for_reversal(
                db,
                receipt,
                f"Estorno do pagamento: {reason}",
                ip_address,
            )

            audit_service.record(
                db,
                action="payment.reverse",
                entity="payment",
                entity_id=str(payment.id),
                details={
                    "invoice_id": payment.invoice_id,
                    "amount_cents": payment.amount_cents,
                    "reason": reason,
                },
                ip_address=ip_address,
                commit=False,
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise DomainError("Este pagamento já foi estornado.") from exc
        except Exception:
            db.rollback()
            raise
    return reversal


def payments_for_invoice(db: Session, invoice_id: int) -> list[PaymentRow]:
    statement = (
        select(Payment)
        .where(Payment.invoice_id == invoice_id)
        .options(
            selectinload(Payment.reversals),
            selectinload(Payment.receipt),
        )
        .order_by(Payment.payment_date.desc(), Payment.id.desc())
    )
    rows = list(db.scalars(statement))
    result: list[PaymentRow] = []
    for payment in rows:
        reversed_cents = sum(item.amount_cents for item in payment.reversals)
        net = max(0, payment.amount_cents - reversed_cents)
        result.append(
            PaymentRow(
                payment=payment,
                net_cents=net,
                reversed=net <= 0,
                receipt=payment.receipt,
            )
        )
    return result


def recent_payments(db: Session, limit: int = 5) -> list[dict[str, Any]]:
    return invoice_service.recent_views(db, limit)


def payments_in_date_range(db: Session, start: date, end: date) -> int:
    return invoice_service.received_between(db, start, end)
