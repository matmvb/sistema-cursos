"""Aulas e registros de frequência."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.foundation import utcnow

if TYPE_CHECKING:
    from app.models.academic import CourseClass
    from app.models.enrollment import Enrollment
    from app.models.people import Student


class AttendanceSession(Base):
    """Aula de uma turma em uma data, com situação e conteúdo."""

    __tablename__ = "attendance_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('scheduled', 'held', 'cancelled')", name="status_valid"
        ),
        CheckConstraint(
            "start_time IS NULL OR end_time IS NULL OR end_time > start_time",
            name="time_range",
        ),
        UniqueConstraint(
            "class_id", "date", "start_time", name="uq_attendance_sessions_class_date_time"
        ),
        Index("ix_attendance_sessions_class_date", "class_id", "date"),
        Index("ix_attendance_sessions_date", "date"),
        Index("ix_attendance_sessions_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    class_id: Mapped[int] = mapped_column(
        ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(12), default="scheduled", server_default=text("'scheduled'"), nullable=False
    )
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

    class_group: Mapped[CourseClass] = relationship()
    records: Mapped[list[AttendanceRecord]] = relationship(
        back_populates="session", order_by="AttendanceRecord.id"
    )


class AttendanceRecord(Base):
    """Frequência de um aluno em uma aula. Uma linha por aluno/aula."""

    __tablename__ = "attendance_records"
    __table_args__ = (
        CheckConstraint(
            "status IN ('present', 'absent', 'justified')", name="status_valid"
        ),
        UniqueConstraint(
            "session_id", "student_id", name="uq_attendance_records_session_student"
        ),
        Index("ix_attendance_records_session_status", "session_id", "status"),
        Index("ix_attendance_records_student_id", "student_id"),
        Index("ix_attendance_records_enrollment_id", "enrollment_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="RESTRICT"), nullable=False
    )
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        server_default=func.now(),
        nullable=False,
    )
    recorded_by: Mapped[str] = mapped_column(
        String(60), default="local", server_default=text("'admin'"), nullable=False
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)

    session: Mapped[AttendanceSession] = relationship(back_populates="records")
    enrollment: Mapped[Enrollment] = relationship()
    student: Mapped[Student] = relationship()


class AttendanceHistory(Base):
    """Histórico imutável de criação/correção de frequência."""

    __tablename__ = "attendance_history"
    __table_args__ = (
        CheckConstraint(
            "source IN ('create', 'correction')", name="source_valid"
        ),
        CheckConstraint(
            "new_status IN ('present', 'absent', 'justified')", name="new_status_valid"
        ),
        CheckConstraint(
            "previous_status IS NULL OR previous_status IN "
            "('present', 'absent', 'justified')",
            name="previous_status_valid",
        ),
        Index(
            "ix_attendance_history_student_changed",
            "student_id",
            "changed_at",
        ),
        Index("ix_attendance_history_attendance_id", "attendance_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    attendance_id: Mapped[int] = mapped_column(
        ForeignKey("attendance_records.id", ondelete="RESTRICT"), nullable=False
    )
    session_id: Mapped[int] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(12), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(12), nullable=True)
    new_status: Mapped[str] = mapped_column(String(12), nullable=False)
    previous_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    actor: Mapped[str] = mapped_column(
        String(60), default="local", server_default=text("'admin'"), nullable=False
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)

    attendance: Mapped[AttendanceRecord] = relationship()
