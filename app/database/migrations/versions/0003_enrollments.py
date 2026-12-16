"""Matrículas e histórico de alterações.

Revision ID: 0003_enrollments
Revises: 0002_registry
Create Date: 2026-12-08 16:25:52.087753
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_enrollments"
down_revision: str | None = "0002_registry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "enrollments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.Column("enrollment_date", sa.Date(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("contracted_value_cents", sa.Integer(), nullable=False),
        sa.Column(
            "discount_type", sa.String(length=10), server_default=sa.text("'fixed'"), nullable=False
        ),
        sa.Column("discount_percent_bp", sa.Integer(), nullable=True),
        sa.Column("discount_cents", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("final_value_cents", sa.Integer(), nullable=False),
        sa.Column("due_day", sa.Integer(), nullable=False),
        sa.Column(
            "status", sa.String(length=12), server_default=sa.text("'active'"), nullable=False
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(discount_type = 'fixed' AND discount_percent_bp IS NULL) OR (discount_type = 'percent' AND discount_percent_bp IS NOT NULL)",
            name=op.f("ck_enrollments_discount_percent_required"),
        ),
        sa.CheckConstraint(
            "discount_type IN ('fixed', 'percent')", name=op.f("ck_enrollments_discount_type_valid")
        ),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'cancelled', 'completed')",
            name=op.f("ck_enrollments_status_valid"),
        ),
        sa.CheckConstraint(
            "contracted_value_cents >= 0", name=op.f("ck_enrollments_contracted_nonnegative")
        ),
        sa.CheckConstraint("discount_cents >= 0", name=op.f("ck_enrollments_discount_nonnegative")),
        sa.CheckConstraint(
            "discount_percent_bp IS NULL OR (discount_percent_bp BETWEEN 0 AND 10000)",
            name=op.f("ck_enrollments_discount_percent_range"),
        ),
        sa.CheckConstraint("due_day BETWEEN 1 AND 31", name=op.f("ck_enrollments_due_day_range")),
        sa.CheckConstraint(
            "final_value_cents = contracted_value_cents - discount_cents",
            name=op.f("ck_enrollments_final_consistent"),
        ),
        sa.CheckConstraint(
            "final_value_cents >= 0",
            name=op.f("ck_enrollments_final_nonnegative"),
        ),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["classes.id"],
            name=op.f("fk_enrollments_class_id_classes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_enrollments_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_enrollments_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_enrollments")),
    )
    with op.batch_alter_table("enrollments", schema=None) as batch_op:
        batch_op.create_index("ix_enrollments_class_id", ["class_id"], unique=False)
        batch_op.create_index("ix_enrollments_status", ["status"], unique=False)
        batch_op.create_index("ix_enrollments_student_id", ["student_id"], unique=False)
        batch_op.create_index(
            "uq_enrollments_active_student_class",
            ["student_id", "class_id"],
            unique=True,
            sqlite_where=sa.text("status = 'active'"),
        )

    op.create_table(
        "enrollment_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("from_status", sa.String(length=12), nullable=True),
        sa.Column("to_status", sa.String(length=12), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column("changes", sa.Text(), nullable=True),
        sa.Column("actor", sa.String(length=60), server_default=sa.text("'admin'"), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.CheckConstraint(
            "source IN ('create', 'update', 'status', 'transfer')",
            name=op.f("ck_enrollment_history_source_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_enrollment_history_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_enrollment_history")),
    )
    with op.batch_alter_table("enrollment_history", schema=None) as batch_op:
        batch_op.create_index(
            "ix_enrollment_history_enrollment_changed_at",
            ["enrollment_id", "changed_at"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("enrollment_history", schema=None) as batch_op:
        batch_op.drop_index("ix_enrollment_history_enrollment_changed_at")

    op.drop_table("enrollment_history")
    with op.batch_alter_table("enrollments", schema=None) as batch_op:
        batch_op.drop_index(
            "uq_enrollments_active_student_class", sqlite_where=sa.text("status = 'active'")
        )
        batch_op.drop_index("ix_enrollments_student_id")
        batch_op.drop_index("ix_enrollments_status")
        batch_op.drop_index("ix_enrollments_class_id")

    op.drop_table("enrollments")
