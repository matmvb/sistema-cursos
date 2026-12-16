"""Frequência: aulas, presenças e períodos efetivos.

Revision ID: 0005_attendance
Revises: 0004_finance
Create Date: 2026-12-09 11:25:21.640349
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_attendance"
down_revision: str | None = "0004_finance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "attendance_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status", sa.String(length=12), server_default=sa.text("'scheduled'"), nullable=False
        ),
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
            "status IN ('scheduled', 'held', 'cancelled')",
            name=op.f("ck_attendance_sessions_status_valid"),
        ),
        sa.CheckConstraint(
            "start_time IS NULL OR end_time IS NULL OR end_time > start_time",
            name=op.f("ck_attendance_sessions_time_range"),
        ),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["classes.id"],
            name=op.f("fk_attendance_sessions_class_id_classes"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_sessions")),
        sa.UniqueConstraint(
            "class_id", "date", "start_time", name="uq_attendance_sessions_class_date_time"
        ),
    )
    with op.batch_alter_table("attendance_sessions", schema=None) as batch_op:
        batch_op.create_index(
            "ix_attendance_sessions_class_date", ["class_id", "date"], unique=False
        )
        batch_op.create_index("ix_attendance_sessions_date", ["date"], unique=False)
        batch_op.create_index("ix_attendance_sessions_status", ["status"], unique=False)

    op.create_table(
        "attendance_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "recorded_at",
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
        sa.Column(
            "recorded_by", sa.String(length=60), server_default=sa.text("'admin'"), nullable=False
        ),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.CheckConstraint(
            "status IN ('present', 'absent', 'justified')",
            name=op.f("ck_attendance_records_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_attendance_records_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["attendance_sessions.id"],
            name=op.f("fk_attendance_records_session_id_attendance_sessions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_attendance_records_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_records")),
        sa.UniqueConstraint(
            "session_id", "student_id", name="uq_attendance_records_session_student"
        ),
    )
    with op.batch_alter_table("attendance_records", schema=None) as batch_op:
        batch_op.create_index(
            "ix_attendance_records_enrollment_id", ["enrollment_id"], unique=False
        )
        batch_op.create_index(
            "ix_attendance_records_session_status", ["session_id", "status"], unique=False
        )
        batch_op.create_index("ix_attendance_records_student_id", ["student_id"], unique=False)

    op.create_table(
        "enrollment_class_periods",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column("class_id", sa.Integer(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["classes.id"],
            name=op.f("fk_enrollment_class_periods_class_id_classes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_enrollment_class_periods_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_enrollment_class_periods")),
    )
    with op.batch_alter_table("enrollment_class_periods", schema=None) as batch_op:
        batch_op.create_index(
            "ix_enrollment_class_periods_class_dates",
            ["class_id", "valid_from", "valid_to"],
            unique=False,
        )
        batch_op.create_index(
            "ix_enrollment_class_periods_enrollment_from",
            ["enrollment_id", "valid_from"],
            unique=False,
        )

    op.create_table(
        "enrollment_status_periods",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'cancelled', 'completed')",
            name=op.f("ck_enrollment_status_periods_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_enrollment_status_periods_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_enrollment_status_periods")),
    )
    with op.batch_alter_table("enrollment_status_periods", schema=None) as batch_op:
        batch_op.create_index(
            "ix_enrollment_status_periods_enrollment_from",
            ["enrollment_id", "valid_from"],
            unique=False,
        )
        batch_op.create_index(
            "ix_enrollment_status_periods_status_dates",
            ["status", "valid_from", "valid_to"],
            unique=False,
        )

    op.create_table(
        "attendance_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("attendance_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=12), nullable=False),
        sa.Column("previous_status", sa.String(length=12), nullable=True),
        sa.Column("new_status", sa.String(length=12), nullable=False),
        sa.Column("previous_notes", sa.Text(), nullable=True),
        sa.Column("new_notes", sa.Text(), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("actor", sa.String(length=60), server_default=sa.text("'admin'"), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.CheckConstraint(
            "new_status IN ('present', 'absent', 'justified')",
            name=op.f("ck_attendance_history_new_status_valid"),
        ),
        sa.CheckConstraint(
            "previous_status IS NULL OR previous_status IN ('present', 'absent', 'justified')",
            name=op.f("ck_attendance_history_previous_status_valid"),
        ),
        sa.CheckConstraint(
            "source IN ('create', 'correction')", name=op.f("ck_attendance_history_source_valid")
        ),
        sa.ForeignKeyConstraint(
            ["attendance_id"],
            ["attendance_records.id"],
            name=op.f("fk_attendance_history_attendance_id_attendance_records"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["attendance_sessions.id"],
            name=op.f("fk_attendance_history_session_id_attendance_sessions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_attendance_history_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_history")),
    )
    with op.batch_alter_table("attendance_history", schema=None) as batch_op:
        batch_op.create_index(
            "ix_attendance_history_attendance_id", ["attendance_id"], unique=False
        )
        batch_op.create_index(
            "ix_attendance_history_student_changed", ["student_id", "changed_at"], unique=False
        )

    # Backfill: cada matrícula existente passa a ter um período efetivo inicial.
    op.execute(
        "INSERT INTO enrollment_class_periods "
        "(enrollment_id, class_id, valid_from, valid_to) "
        "SELECT id, class_id, start_date, NULL FROM enrollments"
    )
    op.execute(
        "INSERT INTO enrollment_status_periods "
        "(enrollment_id, status, valid_from, valid_to) "
        "SELECT id, status, start_date, NULL FROM enrollments"
    )


def downgrade() -> None:
    with op.batch_alter_table("attendance_history", schema=None) as batch_op:
        batch_op.drop_index("ix_attendance_history_student_changed")
        batch_op.drop_index("ix_attendance_history_attendance_id")

    op.drop_table("attendance_history")
    with op.batch_alter_table("enrollment_status_periods", schema=None) as batch_op:
        batch_op.drop_index("ix_enrollment_status_periods_status_dates")
        batch_op.drop_index("ix_enrollment_status_periods_enrollment_from")

    op.drop_table("enrollment_status_periods")
    with op.batch_alter_table("enrollment_class_periods", schema=None) as batch_op:
        batch_op.drop_index("ix_enrollment_class_periods_enrollment_from")
        batch_op.drop_index("ix_enrollment_class_periods_class_dates")

    op.drop_table("enrollment_class_periods")
    with op.batch_alter_table("attendance_records", schema=None) as batch_op:
        batch_op.drop_index("ix_attendance_records_student_id")
        batch_op.drop_index("ix_attendance_records_session_status")
        batch_op.drop_index("ix_attendance_records_enrollment_id")

    op.drop_table("attendance_records")
    with op.batch_alter_table("attendance_sessions", schema=None) as batch_op:
        batch_op.drop_index("ix_attendance_sessions_status")
        batch_op.drop_index("ix_attendance_sessions_date")
        batch_op.drop_index("ix_attendance_sessions_class_date")

    op.drop_table("attendance_sessions")
