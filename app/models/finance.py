"""Cobranças, pagamentos, estornos e recibos."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.foundation import utcnow

if TYPE_CHECKING:
    from app.models.enrollment import Enrollment
    from app.models.people import Student


class Invoice(Base):
    """Mensalidade gerada a partir de uma matrícula (snapshot de valores)."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("original_value_cents >= 0", name="original_nonnegative"),
        CheckConstraint("discount_cents >= 0", name="discount_nonnegative"),
        CheckConstraint(
            "total_cents = original_value_cents - discount_cents",
            name="total_consistent",
        ),
        CheckConstraint("total_cents >= 0", name="total_nonnegative"),
        CheckConstraint(
            "discount_type IN ('fixed', 'percent')", name="discount_type_valid"
        ),
        CheckConstraint(
            "discount_percent_bp IS NULL OR (discount_percent_bp BETWEEN 0 AND 10000)",
            name="discount_percent_range",
        ),
        CheckConstraint(
            "(discount_type = 'fixed' AND discount_percent_bp IS NULL) "
            "OR (discount_type = 'percent' AND discount_percent_bp IS NOT NULL)",
            name="discount_percent_required",
        ),
        CheckConstraint(
            "competence GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'",
            name="competence_format",
        ),
        UniqueConstraint(
            "enrollment_id", "competence", name="uq_invoices_enrollment_competence"
        ),
        Index("ix_invoices_due_date", "due_date"),
        Index("ix_invoices_competence", "competence"),
        Index("ix_invoices_student_id", "student_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    competence: Mapped[str] = mapped_column(String(7), nullable=False)

    description: Mapped[str] = mapped_column(String(200), nullable=False)
    original_value_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_type: Mapped[str] = mapped_column(String(10), nullable=False)
    discount_percent_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False)

    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    enrollment: Mapped[Enrollment] = relationship(back_populates="invoices")
    student: Mapped[Student] = relationship()
    payments: Mapped[list[Payment]] = relationship(
        back_populates="invoice", order_by="Payment.payment_date, Payment.id"
    )
    receipts: Mapped[list[Receipt]] = relationship(back_populates="invoice")


class Payment(Base):
    """Recebimento manual vinculado a uma cobrança. Nunca é apagado."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="amount_positive"),
        CheckConstraint(
            "method IN ('pix', 'cash', 'debit', 'credit', 'transfer', 'other')",
            name="method_valid",
        ),
        Index("ix_payments_invoice_date", "invoice_id", "payment_date"),
        Index("ix_payments_payment_date", "payment_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False
    )
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    actor: Mapped[str] = mapped_column(
        String(60), default="local", server_default=text("'admin'"), nullable=False
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)

    invoice: Mapped[Invoice] = relationship(back_populates="payments")
    reversals: Mapped[list[PaymentReversal]] = relationship(
        back_populates="payment", order_by="PaymentReversal.id"
    )
    receipt: Mapped[Receipt | None] = relationship(
        back_populates="payment", uselist=False
    )


class PaymentReversal(Base):
    """Estorno integral de um pagamento; lançamento compensatório imutável."""

    __tablename__ = "payment_reversals"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="amount_positive"),
        UniqueConstraint("payment_id", name="uq_payment_reversals_payment_id"),
        Index("ix_payment_reversals_date", "reversal_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False
    )
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    reversal_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    actor: Mapped[str] = mapped_column(
        String(60), default="local", server_default=text("'admin'"), nullable=False
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)

    payment: Mapped[Payment] = relationship(back_populates="reversals")


class ReceiptSequence(Base):
    """Sequência única de recibos; nunca retrocede nem reutiliza números."""

    __tablename__ = "receipt_sequence"
    __table_args__ = (
        CheckConstraint("last_number >= 0", name="last_number_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    last_number: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )


class Receipt(Base):
    """Recibo imutável com snapshot dos dados no momento da emissão."""

    __tablename__ = "receipts"
    __table_args__ = (
        CheckConstraint("number > 0", name="number_positive"),
        CheckConstraint("amount_cents > 0", name="amount_positive"),
        Index("ix_receipts_issued_at", "issued_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    payment_id: Mapped[int] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    institution_name: Mapped[str] = mapped_column(String(150), nullable=False)
    institution_document: Mapped[str | None] = mapped_column(String(30), nullable=True)
    institution_address: Mapped[str | None] = mapped_column(String(250), nullable=True)
    institution_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    institution_email: Mapped[str | None] = mapped_column(String(150), nullable=True)

    student_name: Mapped[str] = mapped_column(String(150), nullable=False)
    guardian_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    guardian_cpf: Mapped[str | None] = mapped_column(String(11), nullable=True)
    invoice_competence: Mapped[str] = mapped_column(String(7), nullable=False)
    description: Mapped[str] = mapped_column(String(250), nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)

    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    cancelled_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)

    payment: Mapped[Payment] = relationship(back_populates="receipt")
    invoice: Mapped[Invoice] = relationship(back_populates="receipts")

    @property
    def is_cancelled(self) -> bool:
        return self.cancelled_at is not None
