"""Regras de aulas, elegibilidade e frequência."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, time
from typing import Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.attendance import (
    ATTENDANCE_ABSENT,
    ATTENDANCE_JUSTIFIED,
    ATTENDANCE_LABELS,
    ATTENDANCE_PRESENT,
    ATTENDANCE_STATUSES,
    SESSION_CANCELLED,
    SESSION_HELD,
    SESSION_SCHEDULED,
    attendance_percent,
    attendance_percent_text,
)
from app.core.concurrency import attendance_lock
from app.core.finance import today_sao_paulo
from app.models import (
    AttendanceHistory,
    AttendanceRecord,
    AttendanceSession,
    CourseClass,
    Enrollment,
    EnrollmentClassPeriod,
    EnrollmentStatusPeriod,
    Student,
)
from app.schemas.attendance import AttendanceSessionForm
from app.services import audit_service
from app.services.errors import DomainError


@contextmanager
def _write_guard(db: Session) -> Iterator[None]:
    with attendance_lock:
        try:
            db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
            yield
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise DomainError(
                "A operação entrou em conflito com outro lançamento de frequência."
            ) from exc
        except Exception:
            db.rollback()
            raise


def get_session(db: Session, session_id: int) -> AttendanceSession | None:
    statement = (
        select(AttendanceSession)
        .where(AttendanceSession.id == session_id)
        .options(
            selectinload(AttendanceSession.class_group).selectinload(
                CourseClass.course
            ),
        )
    )
    return db.scalar(statement)


def eligible_students(
    db: Session, class_id: int, lesson_date: date
) -> dict[int, dict[str, Any]]:
    """Alunos com turma e situação efetivas na data da aula."""
    statement = (
        select(Student, Enrollment)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .join(
            EnrollmentClassPeriod,
            EnrollmentClassPeriod.enrollment_id == Enrollment.id,
        )
        .join(
            EnrollmentStatusPeriod,
            EnrollmentStatusPeriod.enrollment_id == Enrollment.id,
        )
        .where(
            EnrollmentClassPeriod.class_id == class_id,
            EnrollmentClassPeriod.valid_from <= lesson_date,
            or_(
                EnrollmentClassPeriod.valid_to.is_(None),
                EnrollmentClassPeriod.valid_to >= lesson_date,
            ),
            EnrollmentStatusPeriod.status == "active",
            EnrollmentStatusPeriod.valid_from <= lesson_date,
            or_(
                EnrollmentStatusPeriod.valid_to.is_(None),
                EnrollmentStatusPeriod.valid_to >= lesson_date,
            ),
        )
        .order_by(func.lower(Student.name), Enrollment.id)
    )
    result: dict[int, dict[str, Any]] = {}
    for student, enrollment in db.execute(statement).all():
        current = result.get(student.id)
        if current is None or enrollment.id > current["enrollment"].id:
            result[student.id] = {"student": student, "enrollment": enrollment}
    return result


def roster(db: Session, session: AttendanceSession) -> list[dict[str, Any]]:
    eligible = eligible_students(db, session.class_id, session.date)
    records = list(
        db.scalars(
            select(AttendanceRecord)
            .where(AttendanceRecord.session_id == session.id)
            .options(
                selectinload(AttendanceRecord.student),
                selectinload(AttendanceRecord.enrollment),
            )
        )
    )
    by_student = {record.student_id: record for record in records}
    rows: list[dict[str, Any]] = []
    for student_id, data in eligible.items():
        rows.append(
            {
                "student": data["student"],
                "enrollment": data["enrollment"],
                "record": by_student.get(student_id),
                "eligible": True,
            }
        )
    for record in records:
        if record.student_id not in eligible:
            rows.append(
                {
                    "student": record.student,
                    "enrollment": record.enrollment,
                    "record": record,
                    "eligible": False,
                }
            )
    rows.sort(key=lambda row: row["student"].name.lower())
    return rows


def lesson_stats(db: Session, session_id: int) -> dict[str, int]:
    rows = db.execute(
        select(AttendanceRecord.status, func.count())
        .where(AttendanceRecord.session_id == session_id)
        .group_by(AttendanceRecord.status)
    ).all()
    counts = {status: count for status, count in rows}
    present = counts.get(ATTENDANCE_PRESENT, 0)
    absent = counts.get(ATTENDANCE_ABSENT, 0)
    justified = counts.get(ATTENDANCE_JUSTIFIED, 0)
    total = present + absent + justified
    return {
        "present": present,
        "absent": absent,
        "justified": justified,
        "total": total,
        "percent": attendance_percent(present, total),
        "percent_text": attendance_percent_text(present, total),
    }


def list_class_sessions(
    db: Session, class_id: int, *, limit: int | None = None
) -> list[AttendanceSession]:
    statement = (
        select(AttendanceSession)
        .where(AttendanceSession.class_id == class_id)
        .order_by(AttendanceSession.date.desc(), AttendanceSession.id.desc())
    )
    if limit:
        statement = statement.limit(limit)
    return list(db.scalars(statement))


def overview(db: Session, today: date) -> dict[str, Any]:
    recent = list(
        db.scalars(
            select(AttendanceSession)
            .where(
                AttendanceSession.status == SESSION_HELD,
                AttendanceSession.date <= today,
            )
            .options(selectinload(AttendanceSession.class_group))
            .order_by(AttendanceSession.date.desc(), AttendanceSession.id.desc())
            .limit(6)
        )
    )
    upcoming = list(
        db.scalars(
            select(AttendanceSession)
            .where(
                AttendanceSession.status == SESSION_SCHEDULED,
                AttendanceSession.date >= today,
            )
            .options(selectinload(AttendanceSession.class_group))
            .order_by(AttendanceSession.date.asc(), AttendanceSession.id.asc())
            .limit(6)
        )
    )
    counts = db.execute(
        select(AttendanceRecord.status, func.count())
        .join(
            AttendanceSession,
            AttendanceSession.id == AttendanceRecord.session_id,
        )
        .where(AttendanceSession.status == SESSION_HELD)
        .group_by(AttendanceRecord.status)
    ).all()
    totals = {status: count for status, count in counts}
    present = totals.get(ATTENDANCE_PRESENT, 0)
    absent = totals.get(ATTENDANCE_ABSENT, 0)
    justified = totals.get(ATTENDANCE_JUSTIFIED, 0)
    total_records = present + absent + justified
    held_sessions = int(
        db.scalar(
            select(func.count())
            .select_from(AttendanceSession)
            .where(AttendanceSession.status == SESSION_HELD)
        )
        or 0
    )
    return {
        "recent": recent,
        "upcoming": upcoming,
        "present": present,
        "absent": absent,
        "justified": justified,
        "total_records": total_records,
        "held_sessions": held_sessions,
        "percent_text": attendance_percent_text(present, total_records),
    }


def _duplicate_session(
    db: Session,
    class_id: int,
    lesson_date: date,
    start_time: time | None,
    exclude_id: int | None = None,
) -> bool:
    conditions = [
        AttendanceSession.class_id == class_id,
        AttendanceSession.date == lesson_date,
        (
            AttendanceSession.start_time.is_(None)
            if start_time is None
            else AttendanceSession.start_time == start_time
        ),
    ]
    if exclude_id is not None:
        conditions.append(AttendanceSession.id != exclude_id)
    return db.scalar(select(AttendanceSession.id).where(*conditions)) is not None


def _validate_class(db: Session, class_id: int) -> CourseClass:
    class_group = db.get(CourseClass, class_id)
    if class_group is None:
        raise DomainError("A turma selecionada não existe.")
    if not class_group.active:
        raise DomainError("A turma selecionada está inativa.")
    return class_group


def create_session(
    db: Session, data: AttendanceSessionForm, ip_address: str | None
) -> AttendanceSession:
    class_group = _validate_class(db, data.class_id)
    if _duplicate_session(db, data.class_id, data.date, data.start_time):
        raise DomainError(
            "Já existe uma aula desta turma nesta data e horário."
        )
    status = data.status if data.status in {SESSION_SCHEDULED, SESSION_HELD} else SESSION_SCHEDULED
    session = AttendanceSession(
        class_id=class_group.id,
        date=data.date,
        start_time=data.start_time,
        end_time=data.end_time,
        description=data.description,
        notes=data.notes,
        status=status,
    )
    db.add(session)
    try:
        db.flush()
        audit_service.record(
            db,
            action="session.create",
            entity="attendance_session",
            entity_id=str(session.id),
            details={
                "class_id": class_group.id,
                "date": data.date.isoformat(),
                "status": status,
            },
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError(
            "Já existe uma aula desta turma nesta data e horário."
        ) from exc
    return session


def update_session(
    db: Session,
    session: AttendanceSession,
    data: AttendanceSessionForm,
    ip_address: str | None,
) -> list[str]:
    if session.status == SESSION_CANCELLED:
        raise DomainError("Aula cancelada não pode ser editada.")
    class_group = _validate_class(db, data.class_id)
    records = int(
        db.scalar(
            select(func.count())
            .select_from(AttendanceRecord)
            .where(AttendanceRecord.session_id == session.id)
        )
        or 0
    )
    if records and (data.class_id != session.class_id or data.date != session.date):
        raise DomainError(
            "Não é possível alterar turma ou data de uma aula que já possui frequência."
        )
    if _duplicate_session(
        db, data.class_id, data.date, data.start_time, exclude_id=session.id
    ):
        raise DomainError(
            "Já existe outra aula desta turma nesta data e horário."
        )

    values = data.model_dump()
    values["class_id"] = class_group.id
    values.pop("status", None)
    changed = [
        field for field, value in values.items() if getattr(session, field) != value
    ]
    if not changed:
        return []
    for field, value in values.items():
        setattr(session, field, value)
    audit_service.record(
        db,
        action="session.update",
        entity="attendance_session",
        entity_id=str(session.id),
        details={"fields": changed},
        ip_address=ip_address,
        commit=False,
    )
    db.commit()
    return changed


def cancel_session(
    db: Session, session: AttendanceSession, ip_address: str | None
) -> None:
    if session.status == SESSION_CANCELLED:
        return
    session.status = SESSION_CANCELLED
    audit_service.record(
        db,
        action="session.cancel",
        entity="attendance_session",
        entity_id=str(session.id),
        details={"class_id": session.class_id, "date": session.date.isoformat()},
        ip_address=ip_address,
        commit=False,
    )
    db.commit()


def _history_entry(
    db: Session,
    record: AttendanceRecord,
    *,
    source: str,
    previous_status: str | None,
    new_status: str,
    previous_notes: str | None,
    new_notes: str | None,
    justification: str | None,
    ip_address: str | None,
) -> None:
    db.add(
        AttendanceHistory(
            attendance_id=record.id,
            session_id=record.session_id,
            student_id=record.student_id,
            source=source,
            previous_status=previous_status,
            new_status=new_status,
            previous_notes=previous_notes,
            new_notes=new_notes,
            justification=justification,
            actor="local",
            ip_address=ip_address,
        )
    )


def save_attendance(
    db: Session,
    session_id: int,
    entries: list[dict[str, Any]],
    justification: str | None,
    ip_address: str | None,
) -> dict[str, int]:
    with _write_guard(db):
        session = db.get(AttendanceSession, session_id)
        if session is None:
            raise DomainError("Aula não encontrada.")
        if session.status == SESSION_CANCELLED:
            raise DomainError("Não é possível lançar frequência em aula cancelada.")

        eligible = eligible_students(db, session.class_id, session.date)
        existing_records = {
            record.student_id: record
            for record in db.scalars(
                select(AttendanceRecord).where(
                    AttendanceRecord.session_id == session.id
                )
            )
        }
        created = 0
        updated = 0
        corrections: list[tuple[AttendanceRecord, str, str | None]] = []

        for entry in entries:
            status = (entry.get("status") or "").strip()
            if not status:
                continue
            if status not in ATTENDANCE_STATUSES:
                raise DomainError("Situação de frequência inválida.")
            try:
                student_id = int(entry["student_id"])
            except (TypeError, ValueError) as exc:
                raise DomainError("Aluno inválido na lista de frequência.") from exc
            notes = (entry.get("notes") or "").strip() or None
            if notes and len(notes) > 2000:
                raise DomainError("Observação da frequência muito longa.")

            record = existing_records.get(student_id)
            if record is None:
                data = eligible.get(student_id)
                if data is None:
                    raise DomainError(
                        "O aluno não possui matrícula ativa compatível com a "
                        "turma e a data da aula."
                    )
                record = AttendanceRecord(
                    session_id=session.id,
                    enrollment_id=data["enrollment"].id,
                    student_id=student_id,
                    status=status,
                    notes=notes,
                    recorded_by="local",
                    ip_address=ip_address,
                )
                db.add(record)
                db.flush()
                _history_entry(
                    db,
                    record,
                    source="create",
                    previous_status=None,
                    new_status=status,
                    previous_notes=None,
                    new_notes=notes,
                    justification=None,
                    ip_address=ip_address,
                )
                existing_records[student_id] = record
                created += 1
            else:
                if record.status == status and record.notes == notes:
                    continue
                corrections.append((record, status, notes))

        if corrections and not (justification or "").strip():
            raise DomainError(
                "Informe a justificativa para corrigir frequência já registrada."
            )

        for record, status, notes in corrections:
            previous_status = record.status
            previous_notes = record.notes
            record.status = status
            record.notes = notes
            _history_entry(
                db,
                record,
                source="correction",
                previous_status=previous_status,
                new_status=status,
                previous_notes=previous_notes,
                new_notes=notes,
                justification=justification,
                ip_address=ip_address,
            )
            updated += 1

        if created or updated:
            if session.status == SESSION_SCHEDULED:
                session.status = SESSION_HELD
            audit_service.record(
                db,
                action="attendance.save",
                entity="attendance_session",
                entity_id=str(session.id),
                details={
                    "session_id": session.id,
                    "date": session.date.isoformat(),
                    "created": created,
                    "updated": updated,
                },
                ip_address=ip_address,
                commit=False,
            )
        if not created and not updated:
            raise DomainError("Nenhum registro de frequência foi alterado.")
    return {"created": created, "updated": updated}


def attendance_summary(
    db: Session,
    *,
    class_id: int | None = None,
    student_id: int | None = None,
    start: date | None = None,
    end: date | None = None,
) -> dict[str, Any]:
    conditions = [AttendanceSession.status == SESSION_HELD]
    if class_id is not None:
        conditions.append(AttendanceSession.class_id == class_id)
    if student_id is not None:
        conditions.append(AttendanceRecord.student_id == student_id)
    if start is not None:
        conditions.append(AttendanceSession.date >= start)
    if end is not None:
        conditions.append(AttendanceSession.date <= end)
    rows = db.execute(
        select(AttendanceRecord.status, func.count())
        .join(
            AttendanceSession,
            AttendanceSession.id == AttendanceRecord.session_id,
        )
        .where(*conditions)
        .group_by(AttendanceRecord.status)
    ).all()
    counts = {status: count for status, count in rows}
    present = counts.get(ATTENDANCE_PRESENT, 0)
    absent = counts.get(ATTENDANCE_ABSENT, 0)
    justified = counts.get(ATTENDANCE_JUSTIFIED, 0)
    total = present + absent + justified
    return {
        "present": present,
        "absent": absent,
        "justified": justified,
        "total": total,
        "percent": attendance_percent(present, total),
        "percent_text": attendance_percent_text(present, total),
    }


def student_history(
    db: Session,
    student_id: int,
    *,
    class_id: int | None = None,
    start: date | None = None,
    end: date | None = None,
) -> tuple[list[AttendanceRecord], dict[str, Any]]:
    conditions = [
        AttendanceRecord.student_id == student_id,
        AttendanceSession.status == SESSION_HELD,
    ]
    if class_id is not None:
        conditions.append(AttendanceSession.class_id == class_id)
    if start is not None:
        conditions.append(AttendanceSession.date >= start)
    if end is not None:
        conditions.append(AttendanceSession.date <= end)
    records = list(
        db.scalars(
            select(AttendanceRecord)
            .join(
                AttendanceSession,
                AttendanceSession.id == AttendanceRecord.session_id,
            )
            .where(*conditions)
            .options(
                selectinload(AttendanceRecord.session)
                .selectinload(AttendanceSession.class_group)
                .selectinload(CourseClass.course)
            )
            .order_by(AttendanceSession.date.desc(), AttendanceSession.id.desc())
        )
    )
    return records, attendance_summary(
        db, student_id=student_id, class_id=class_id, start=start, end=end
    )


def class_report(
    db: Session,
    class_id: int,
    *,
    start: date | None = None,
    end: date | None = None,
) -> list[dict[str, Any]]:
    conditions = [
        AttendanceSession.status == SESSION_HELD,
        AttendanceSession.class_id == class_id,
    ]
    if start is not None:
        conditions.append(AttendanceSession.date >= start)
    if end is not None:
        conditions.append(AttendanceSession.date <= end)
    rows = db.execute(
        select(Student, AttendanceRecord.status, func.count())
        .join(Student, Student.id == AttendanceRecord.student_id)
        .join(
            AttendanceSession,
            AttendanceSession.id == AttendanceRecord.session_id,
        )
        .where(*conditions)
        .group_by(Student.id, AttendanceRecord.status)
    ).all()
    grouped: dict[int, dict[str, Any]] = {}
    for student, status, count in rows:
        item = grouped.setdefault(
            student.id,
            {
                "student": student,
                "present": 0,
                "absent": 0,
                "justified": 0,
                "total": 0,
            },
        )
        item[status] = count
        item["total"] += count
    for item in grouped.values():
        item["percent"] = attendance_percent(item["present"], item["total"])
        item["percent_text"] = attendance_percent_text(
            item["present"], item["total"]
        )

    # Inclui alunos com vínculo efetivo no fim do período, mesmo sem registros.
    reference = end or today_sao_paulo()
    for data in eligible_students(db, class_id, reference).values():
        student = data["student"]
        if student.id not in grouped:
            grouped[student.id] = {
                "student": student,
                "present": 0,
                "absent": 0,
                "justified": 0,
                "total": 0,
                "percent": None,
                "percent_text": "—",
            }
    return sorted(grouped.values(), key=lambda item: item["student"].name.lower())


def status_counts() -> dict[str, str]:
    return ATTENDANCE_LABELS
