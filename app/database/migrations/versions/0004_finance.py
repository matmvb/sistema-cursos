"""Financeiro: cobranças, pagamentos, estornos e recibos.

Revision ID: 0004_finance
Revises: 0003_enrollments
Create Date: 2026-12-09 10:34:47.595647
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_finance"
down_revision: str | None = "0003_enrollments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "receipt_sequence",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("last_number", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "last_number >= 0", name=op.f("ck_receipt_sequence_last_number_nonnegative")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_receipt_sequence")),
    )
    op.execute("INSERT INTO receipt_sequence (id, last_number) VALUES (1, 0)")

    op.create_table(
        "invoices",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("competence", sa.String(length=7), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("original_value_cents", sa.Integer(), nullable=False),
        sa.Column("discount_type", sa.String(length=10), nullable=False),
        sa.Column("discount_percent_bp", sa.Integer(), nullable=True),
        sa.Column("discount_cents", sa.Integer(), nullable=False),
        sa.Column("total_cents", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(discount_type = 'fixed' AND discount_percent_bp IS NULL) OR (discount_type = 'percent' AND discount_percent_bp IS NOT NULL)",
            name=op.f("ck_invoices_discount_percent_required"),
        ),
        sa.CheckConstraint(
            "competence GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'",
            name=op.f("ck_invoices_competence_format"),
        ),
        sa.CheckConstraint(
            "discount_type IN ('fixed', 'percent')", name=op.f("ck_invoices_discount_type_valid")
        ),
        sa.CheckConstraint("discount_cents >= 0", name=op.f("ck_invoices_discount_nonnegative")),
        sa.CheckConstraint(
            "discount_percent_bp IS NULL OR (discount_percent_bp BETWEEN 0 AND 10000)",
            name=op.f("ck_invoices_discount_percent_range"),
        ),
        sa.CheckConstraint(
            "original_value_cents >= 0", name=op.f("ck_invoices_original_nonnegative")
        ),
        sa.CheckConstraint(
            "total_cents = original_value_cents - discount_cents",
            name=op.f("ck_invoices_total_consistent"),
        ),
        sa.CheckConstraint("total_cents >= 0", name=op.f("ck_invoices_total_nonnegative")),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_invoices_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_invoices_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoices")),
        sa.UniqueConstraint(
            "enrollment_id", "competence", name="uq_invoices_enrollment_competence"
        ),
    )
    with op.batch_alter_table("invoices", schema=None) as batch_op:
        batch_op.create_index("ix_invoices_competence", ["competence"], unique=False)
        batch_op.create_index("ix_invoices_due_date", ["due_date"], unique=False)
        batch_op.create_index("ix_invoices_student_id", ["student_id"], unique=False)

    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("actor", sa.String(length=60), server_default=sa.text("'admin'"), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.CheckConstraint(
            "method IN ('pix', 'cash', 'debit', 'credit', 'transfer', 'other')",
            name=op.f("ck_payments_method_valid"),
        ),
        sa.CheckConstraint("amount_cents > 0", name=op.f("ck_payments_amount_positive")),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["invoices.id"],
            name=op.f("fk_payments_invoice_id_invoices"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
    )
    with op.batch_alter_table("payments", schema=None) as batch_op:
        batch_op.create_index(
            "ix_payments_invoice_date", ["invoice_id", "payment_date"], unique=False
        )
        batch_op.create_index("ix_payments_payment_date", ["payment_date"], unique=False)

    op.create_table(
        "payment_reversals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("payment_id", sa.Integer(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("reversal_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("actor", sa.String(length=60), server_default=sa.text("'admin'"), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.CheckConstraint("amount_cents > 0", name=op.f("ck_payment_reversals_amount_positive")),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_payment_reversals_payment_id_payments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_reversals")),
        sa.UniqueConstraint("payment_id", name="uq_payment_reversals_payment_id"),
    )
    with op.batch_alter_table("payment_reversals", schema=None) as batch_op:
        batch_op.create_index("ix_payment_reversals_date", ["reversal_date"], unique=False)

    op.create_table(
        "receipts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("payment_id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.Integer(), nullable=False),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("institution_name", sa.String(length=150), nullable=False),
        sa.Column("institution_document", sa.String(length=30), nullable=True),
        sa.Column("institution_address", sa.String(length=250), nullable=True),
        sa.Column("institution_phone", sa.String(length=30), nullable=True),
        sa.Column("institution_email", sa.String(length=150), nullable=True),
        sa.Column("student_name", sa.String(length=150), nullable=False),
        sa.Column("guardian_name", sa.String(length=150), nullable=True),
        sa.Column("guardian_cpf", sa.String(length=11), nullable=True),
        sa.Column("invoice_competence", sa.String(length=7), nullable=False),
        sa.Column("description", sa.String(length=250), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("payment_method", sa.String(length=20), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("cancelled_by", sa.String(length=60), nullable=True),
        sa.Column("cancelled_ip", sa.String(length=45), nullable=True),
        sa.CheckConstraint("amount_cents > 0", name=op.f("ck_receipts_amount_positive")),
        sa.CheckConstraint("number > 0", name=op.f("ck_receipts_number_positive")),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["invoices.id"],
            name=op.f("fk_receipts_invoice_id_invoices"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_receipts_payment_id_payments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_receipts")),
        sa.UniqueConstraint("number", name=op.f("uq_receipts_number")),
        sa.UniqueConstraint("payment_id", name=op.f("uq_receipts_payment_id")),
    )
    with op.batch_alter_table("receipts", schema=None) as batch_op:
        batch_op.create_index("ix_receipts_issued_at", ["issued_at"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("receipts", schema=None) as batch_op:
        batch_op.drop_index("ix_receipts_issued_at")

    op.drop_table("receipts")
    with op.batch_alter_table("payment_reversals", schema=None) as batch_op:
        batch_op.drop_index("ix_payment_reversals_date")

    op.drop_table("payment_reversals")
    with op.batch_alter_table("payments", schema=None) as batch_op:
        batch_op.drop_index("ix_payments_payment_date")
        batch_op.drop_index("ix_payments_invoice_date")

    op.drop_table("payments")
    with op.batch_alter_table("invoices", schema=None) as batch_op:
        batch_op.drop_index("ix_invoices_student_id")
        batch_op.drop_index("ix_invoices_due_date")
        batch_op.drop_index("ix_invoices_competence")

    op.drop_table("invoices")
    op.drop_table("receipt_sequence")
