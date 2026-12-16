"""Matrículas e histórico de alterações."""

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
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.foundation import utcnow

if TYPE_CHECKING:
    from app.models.academic import Course, CourseClass
    from app.models.finance import Invoice
    from app.models.people import Student


class Enrollment(Base):
    """Matrícula de um aluno em uma turma de um curso."""

    __tablename__ = "enrollments"
    __table_args__ = (
        CheckConstraint("contracted_value_cents >= 0", name="contracted_nonnegative"),
        CheckConstraint("discount_cents >= 0", name="discount_nonnegative"),
        CheckConstraint(
            "final_value_cents = contracted_value_cents - discount_cents",
            name="final_consistent",
        ),
        CheckConstraint("final_value_cents >= 0", name="final_nonnegative"),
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
        CheckConstraint("due_day BETWEEN 1 AND 31", name="due_day_range"),
        CheckConstraint(
            "status IN ('active', 'suspended', 'cancelled', 'completed')",
            name="status_valid",
        ),
        Index("ix_enrollments_student_id", "student_id"),
        Index("ix_enrollments_class_id", "class_id"),
        Index("ix_enrollments_status", "status"),
        Index(
            "uq_enrollments_active_student_class",
            "student_id",
            "class_id",
            unique=True,
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False
    )
    class_id: Mapped[int] = mapped_column(
        ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False
    )

    enrollment_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)

    contracted_value_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_type: Mapped[str] = mapped_column(
        String(10), default="fixed", server_default=text("'fixed'"), nullable=False
    )
    discount_percent_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_cents: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    final_value_cents: Mapped[int] = mapped_column(Integer, nullable=False)

    due_day: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(12), default="active", server_default=text("'active'"), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        server_default=func.now(),
        nullable=False,
    )

    student: Mapped[Student] = relationship(back_populates="enrollments")
    course: Mapped[Course] = relationship(back_populates="enrollments")
    class_group: Mapped[CourseClass] = relationship(back_populates="enrollments")
    history: Mapped[list[EnrollmentHistory]] = relationship(
        back_populates="enrollment", order_by="EnrollmentHistory.id"
    )
    invoices: Mapped[list[Invoice]] = relationship(back_populates="enrollment")
    class_periods: Mapped[list[EnrollmentClassPeriod]] = relationship(
        back_populates="enrollment", order_by="EnrollmentClassPeriod.valid_from"
    )
    status_periods: Mapped[list[EnrollmentStatusPeriod]] = relationship(
        back_populates="enrollment", order_by="EnrollmentStatusPeriod.valid_from"
    )


class EnrollmentClassPeriod(Base):
    """Período efetivo de vínculo do aluno com uma turma.

    Permite saber em qual turma o aluno estava em uma data histórica após
    transferências, sem depender apenas da turma atual.
    """

    __tablename__ = "enrollment_class_periods"
    __table_args__ = (
        Index(
            "ix_enrollment_class_periods_enrollment_from",
            "enrollment_id",
            "valid_from",
        ),
        Index(
            "ix_enrollment_class_periods_class_dates",
            "class_id",
            "valid_from",
            "valid_to",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), nullable=False
    )
    class_id: Mapped[int] = mapped_column(
        ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False
    )
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)

    enrollment: Mapped[Enrollment] = relationship(back_populates="class_periods")


class EnrollmentStatusPeriod(Base):
    """Período efetivo de uma situação da matrícula (ativa, suspensa etc.)."""

    __tablename__ = "enrollment_status_periods"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'suspended', 'cancelled', 'completed')",
            name="status_valid",
        ),
        Index(
            "ix_enrollment_status_periods_enrollment_from",
            "enrollment_id",
            "valid_from",
        ),
        Index(
            "ix_enrollment_status_periods_status_dates",
            "status",
            "valid_from",
            "valid_to",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)

    enrollment: Mapped[Enrollment] = relationship(back_populates="status_periods")


class EnrollmentHistory(Base):
    """Registro imutável de cada alteração relevante da matrícula."""
    __tablename__ = "enrollment_history"
    __table_args__ = (
        CheckConstraint(
            "source IN ('create', 'update', 'status', 'transfer')",
            name="source_valid",
        ),
        Index(
            "ix_enrollment_history_enrollment_changed_at",
            "enrollment_id",
            "changed_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), nullable=False
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(12), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(12), nullable=True)
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    changes: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor: Mapped[str] = mapped_column(
        String(60), default="local", server_default=text("'admin'"), nullable=False
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)

    enrollment: Mapped[Enrollment] = relationship(back_populates="history")
