"""Regras de negócio das matrículas, vagas, histórico e transferências."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.concurrency import capacity_lock
from app.core.enrollment import (
    BLOCKING_STATUSES,
    DISCOUNT_LABELS,
    JUSTIFICATION_REQUIRED_FOR,
    STATUS_ACTIVE,
    STATUSES,
    TERMINAL_STATUSES,
    can_transition,
    source_label,
    status_label,
)
from app.core.finance import today_sao_paulo
from app.core.formatting import format_cents_brl, format_date_br
from app.core.pagination import PER_PAGE, Page, paginate
from app.models import (
    Course,
    CourseClass,
    Enrollment,
    EnrollmentClassPeriod,
    EnrollmentHistory,
    EnrollmentStatusPeriod,
    Student,
)
from app.schemas.common import format_percent
from app.schemas.enrollment import (
    EnrollmentEditForm,
    EnrollmentForm,
    TransferForm,
)
from app.services import audit_service
from app.services.errors import DomainError
from app.services.search import digits_contains, text_contains


@dataclass(frozen=True)
class Occupancy:
    class_id: int
    capacity: int
    active: int = 0
    suspended: int = 0
    cancelled: int = 0
    completed: int = 0

    @property
    def total(self) -> int:
        return self.active + self.suspended + self.cancelled + self.completed

    @property
    def available(self) -> int:
        return max(0, self.capacity - self.active)

    @property
    def overbooked(self) -> int:
        return max(0, self.active - self.capacity)

    @property
    def usage_percent(self) -> int:
        if self.capacity <= 0:
            return 0
        return min(100, (self.active * 100) // self.capacity)

    @property
    def is_full(self) -> bool:
        return self.active >= self.capacity


@contextmanager
def _write_guard(db: Session) -> Iterator[None]:
    """Serializa a reserva de vagas entre threads e entre processos.

    O lock protege o processo único do servidor; o BEGIN IMMEDIATE garante o
    bloqueio de escrita do SQLite para que a contagem e a inserção aconteçam
    dentro da mesma transação, mesmo com outro processo.
    """
    with capacity_lock:
        try:
            db.rollback()
            db.execute(text("BEGIN IMMEDIATE"))
            yield
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise DomainError(
                "A operação não pôde ser concluída: existe conflito com outra "
                "matrícula ou restrição de integridade."
            ) from exc
        except Exception:
            db.rollback()
            raise


def _active_count(db: Session, class_id: int, *, exclude_id: int | None = None) -> int:
    statement = (
        select(func.count())
        .select_from(Enrollment)
        .where(
            Enrollment.class_id == class_id,
            Enrollment.status == STATUS_ACTIVE,
        )
    )
    if exclude_id is not None:
        statement = statement.where(Enrollment.id != exclude_id)
    return int(db.scalar(statement) or 0)


def _occupancy_from_counts(
    class_id: int, capacity: int, counts: dict[str, int]
) -> Occupancy:
    return Occupancy(
        class_id=class_id,
        capacity=capacity,
        active=counts.get("active", 0),
        suspended=counts.get("suspended", 0),
        cancelled=counts.get("cancelled", 0),
        completed=counts.get("completed", 0),
    )


def occupancy(db: Session, class_id: int) -> Occupancy:
    class_group = db.get(CourseClass, class_id)
    if class_group is None:
        return Occupancy(class_id=class_id, capacity=0)
    rows = db.execute(
        select(Enrollment.status, func.count())
        .where(Enrollment.class_id == class_id)
        .group_by(Enrollment.status)
    ).all()
    return _occupancy_from_counts(
        class_id, class_group.capacity, {status: count for status, count in rows}
    )


def occupancy_map(db: Session, class_ids: list[int]) -> dict[int, Occupancy]:
    if not class_ids:
        return {}
    capacities = dict(
        db.execute(
            select(CourseClass.id, CourseClass.capacity).where(
                CourseClass.id.in_(class_ids)
            )
        ).all()
    )
    rows = db.execute(
        select(Enrollment.class_id, Enrollment.status, func.count())
        .where(Enrollment.class_id.in_(class_ids))
        .group_by(Enrollment.class_id, Enrollment.status)
    ).all()
    grouped: dict[int, dict[str, int]] = {}
    for class_id, status, count in rows:
        grouped.setdefault(class_id, {})[status] = count
    return {
        class_id: _occupancy_from_counts(
            class_id, capacities.get(class_id, 0), grouped.get(class_id, {})
        )
        for class_id in class_ids
    }


def _ensure_vacancy(
    db: Session,
    class_group: CourseClass,
    *,
    exclude_enrollment_id: int | None = None,
    override_justification: str | None = None,
) -> bool:
    occupied = _active_count(
        db, class_group.id, exclude_id=exclude_enrollment_id
    )
    if occupied < class_group.capacity:
        return False
    justification = (override_justification or "").strip()
    if len(justification) < 5:
        raise DomainError(
            f"Turma sem vagas: {occupied} de {class_group.capacity} ocupadas. "
            "Para exceder a capacidade é obrigatória uma justificativa auditada."
        )
    return True


def _ensure_no_duplicate(
    db: Session,
    student_id: int,
    class_id: int,
    *,
    exclude_id: int | None = None,
) -> None:
    statement = select(Enrollment.id).where(
        Enrollment.student_id == student_id,
        Enrollment.class_id == class_id,
        Enrollment.status.in_(BLOCKING_STATUSES),
    )
    if exclude_id is not None:
        statement = statement.where(Enrollment.id != exclude_id)
    if db.scalar(statement) is not None:
        raise DomainError(
            "Este aluno já possui matrícula ativa ou suspensa nesta turma."
        )


def _validate_enrollment_target(
    db: Session,
    *,
    student: Student | None,
    course: Course | None,
    class_group: CourseClass | None,
) -> None:
    if student is None:
        raise DomainError("O aluno selecionado não existe.")
    if not student.active:
        raise DomainError("O aluno selecionado está inativo.")
    if course is None:
        raise DomainError("O curso selecionado não existe.")
    if class_group is None:
        raise DomainError("A turma selecionada não existe.")
    if not course.active:
        raise DomainError("O curso selecionado está inativo.")
    if not class_group.active:
        raise DomainError("A turma selecionada está inativa.")
    if class_group.course_id != course.id:
        raise DomainError("A turma selecionada não pertence ao curso informado.")


def _open_class_period(
    db: Session, enrollment: Enrollment, class_id: int, valid_from: date
) -> None:
    db.add(
        EnrollmentClassPeriod(
            enrollment_id=enrollment.id,
            class_id=class_id,
            valid_from=valid_from,
            valid_to=None,
        )
    )


def _close_class_periods(
    db: Session, enrollment: Enrollment, effective: date
) -> None:
    periods = db.scalars(
        select(EnrollmentClassPeriod).where(
            EnrollmentClassPeriod.enrollment_id == enrollment.id,
            EnrollmentClassPeriod.valid_to.is_(None),
        )
    )
    for period in periods:
        period.valid_to = effective - timedelta(days=1)


def _open_status_period(
    db: Session, enrollment: Enrollment, status: str, valid_from: date
) -> None:
    db.add(
        EnrollmentStatusPeriod(
            enrollment_id=enrollment.id,
            status=status,
            valid_from=valid_from,
            valid_to=None,
        )
    )


def _close_status_periods(
    db: Session, enrollment: Enrollment, effective: date
) -> None:
    periods = db.scalars(
        select(EnrollmentStatusPeriod).where(
            EnrollmentStatusPeriod.enrollment_id == enrollment.id,
            EnrollmentStatusPeriod.valid_to.is_(None),
        )
    )
    for period in periods:
        period.valid_to = effective - timedelta(days=1)


def _shift_initial_periods(
    db: Session, enrollment: Enrollment, start_date: date
) -> None:
    class_period = db.scalar(
        select(EnrollmentClassPeriod)
        .where(EnrollmentClassPeriod.enrollment_id == enrollment.id)
        .order_by(EnrollmentClassPeriod.valid_from, EnrollmentClassPeriod.id)
    )
    if class_period is not None:
        class_period.valid_from = start_date
    status_period = db.scalar(
        select(EnrollmentStatusPeriod)
        .where(EnrollmentStatusPeriod.enrollment_id == enrollment.id)
        .order_by(EnrollmentStatusPeriod.valid_from, EnrollmentStatusPeriod.id)
    )
    if status_period is not None:
        status_period.valid_from = start_date


def get_enrollment(db: Session, enrollment_id: int) -> Enrollment | None:
    statement = (
        select(Enrollment)
        .where(Enrollment.id == enrollment_id)
        .options(
            selectinload(Enrollment.student),
            selectinload(Enrollment.course),
            selectinload(Enrollment.class_group),
        )
    )
    return db.scalar(statement)


def list_enrollments(
    db: Session,
    *,
    q: str = "",
    status: str = "all",
    course_id: int | None = None,
    class_id: int | None = None,
    page: int | str | None = 1,
) -> Page:
    conditions = []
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
        course_ids = select(Course.id).where(text_contains(Course.name, term))
        class_ids = select(CourseClass.id).where(text_contains(CourseClass.name, term))
        conditions.append(
            or_(
                Enrollment.student_id.in_(student_ids),
                Enrollment.course_id.in_(course_ids),
                Enrollment.class_id.in_(class_ids),
            )
        )

    state = status
    if state in STATUSES:
        conditions.append(Enrollment.status == state)
    if course_id is not None:
        conditions.append(Enrollment.course_id == course_id)
    if class_id is not None:
        conditions.append(Enrollment.class_id == class_id)

    return paginate(
        db,
        Enrollment,
        conditions,
        (Enrollment.enrollment_date.desc(), Enrollment.id.desc()),
        page,
        PER_PAGE,
        options=(
            selectinload(Enrollment.student),
            selectinload(Enrollment.course),
            selectinload(Enrollment.class_group),
        ),
    )


def student_choices(db: Session) -> list[Student]:
    return list(
        db.scalars(
            select(Student)
            .where(Student.active.is_(True))
            .order_by(func.lower(Student.name), Student.id)
        )
    )


def class_choices(
    db: Session,
    *,
    course_id: int | None = None,
    include_ids: set[int] | None = None,
) -> list[CourseClass]:
    statement = (
        select(CourseClass)
        .where(CourseClass.active.is_(True))
        .options(selectinload(CourseClass.course))
        .order_by(func.lower(CourseClass.name), CourseClass.id)
    )
    if course_id is not None:
        statement = statement.where(CourseClass.course_id == course_id)
    if include_ids:
        statement = statement.where(CourseClass.id.in_(include_ids))
    return list(db.scalars(statement))


def student_enrollments(db: Session, student_id: int) -> list[Enrollment]:
    return list(
        db.scalars(
            select(Enrollment)
            .where(Enrollment.student_id == student_id)
            .options(
                selectinload(Enrollment.course),
                selectinload(Enrollment.class_group),
            )
            .order_by(Enrollment.enrollment_date.desc(), Enrollment.id.desc())
        )
    )


def class_enrollments(db: Session, class_id: int) -> list[Enrollment]:
    return list(
        db.scalars(
            select(Enrollment)
            .join(Student, Enrollment.student_id == Student.id)
            .where(Enrollment.class_id == class_id)
            .options(selectinload(Enrollment.student))
            .order_by(func.lower(Student.name), Student.id)
        )
    )


def history_entries(db: Session, enrollment_id: int) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(EnrollmentHistory)
        .where(EnrollmentHistory.enrollment_id == enrollment_id)
        .order_by(EnrollmentHistory.changed_at.desc(), EnrollmentHistory.id.desc())
    )
    result: list[dict[str, Any]] = []
    for row in rows:
        changes = json.loads(row.changes) if row.changes else []
        result.append(
            {
                "changed_at": row.changed_at,
                "source": row.source,
                "source_label": source_label(row.source),
                "from_status": row.from_status,
                "from_status_label": status_label(row.from_status) if row.from_status else None,
                "to_status": row.to_status,
                "to_status_label": status_label(row.to_status) if row.to_status else None,
                "justification": row.justification,
                "actor": row.actor,
                "ip_address": row.ip_address,
                "changes": changes,
            }
        )
    return result


# --- Histórico ---------------------------------------------------------------


def _change(field: str, label: str, before: Any, after: Any) -> dict[str, str]:
    return {
        "field": field,
        "label": label,
        "before": "—" if before in (None, "") else str(before),
        "after": "—" if after in (None, "") else str(after),
    }


def _money(value: int) -> str:
    return format_cents_brl(value)


def _date(value: date | None) -> str:
    return format_date_br(value) if value else "—"


def _discount_type(value: str) -> str:
    return DISCOUNT_LABELS.get(value, value)


def _status(value: str | None) -> str:
    return status_label(value) if value else "—"


def _record_history(
    db: Session,
    enrollment: Enrollment,
    *,
    source: str,
    changes: list[dict[str, str]],
    justification: str | None = None,
    from_status: str | None = None,
    to_status: str | None = None,
    ip_address: str | None = None,
) -> None:
    db.add(
        EnrollmentHistory(
            enrollment_id=enrollment.id,
            source=source,
            from_status=from_status,
            to_status=to_status,
            justification=justification,
            changes=json.dumps(changes, ensure_ascii=False) if changes else None,
            actor="local",
            ip_address=ip_address,
        )
    )


def _initial_changes(
    enrollment: Enrollment,
    student: Student,
    course: Course,
    class_group: CourseClass,
) -> list[dict[str, str]]:
    changes = [
        _change("student", "Aluno", None, student.name),
        _change("course", "Curso", None, course.name),
        _change("class_id", "Turma", None, class_group.name),
        _change("enrollment_date", "Data da matrícula", None, _date(enrollment.enrollment_date)),
        _change("start_date", "Data de início", None, _date(enrollment.start_date)),
        _change(
            "contracted_value_cents",
            "Valor contratado",
            None,
            _money(enrollment.contracted_value_cents),
        ),
        _change(
            "discount_type",
            "Tipo de desconto",
            None,
            _discount_type(enrollment.discount_type),
        ),
        _change("discount_cents", "Desconto", None, _money(enrollment.discount_cents)),
    ]
    if enrollment.discount_type == "percent":
        changes.append(
            _change(
                "discount_percent_bp",
                "Percentual de desconto",
                None,
                format_percent(enrollment.discount_percent_bp),
            )
        )
    changes.extend(
        [
            _change(
                "final_value_cents",
                "Valor final",
                None,
                _money(enrollment.final_value_cents),
            ),
            _change("due_day", "Dia de vencimento", None, f"{enrollment.due_day}"),
            _change("status", "Situação", None, _status(enrollment.status)),
        ]
    )
    return changes


def _update_changes(enrollment: Enrollment, data: EnrollmentEditForm) -> list[dict[str, str]]:
    pairs = [
        ("start_date", "Data de início", _date(enrollment.start_date), _date(data.start_date)),
        (
            "contracted_value_cents",
            "Valor contratado",
            _money(enrollment.contracted_value_cents),
            _money(data.contracted_value_cents),
        ),
        (
            "discount_type",
            "Tipo de desconto",
            _discount_type(enrollment.discount_type),
            _discount_type(data.discount_type),
        ),
        (
            "discount_cents",
            "Desconto",
            _money(enrollment.discount_cents),
            _money(data.discount_cents),
        ),
        (
            "discount_percent_bp",
            "Percentual de desconto",
            format_percent(enrollment.discount_percent_bp),
            format_percent(data.discount_percent_bp),
        ),
        (
            "final_value_cents",
            "Valor final",
            _money(enrollment.final_value_cents),
            _money(data.final_value_cents),
        ),
        ("due_day", "Dia de vencimento", f"{enrollment.due_day}", f"{data.due_day}"),
        ("notes", "Observações", enrollment.notes or "—", data.notes or "—"),
    ]
    return [
        _change(field, label, before, after)
        for field, label, before, after in pairs
        if before != after
    ]


# --- Comandos ----------------------------------------------------------------


def create_enrollment(
    db: Session, data: EnrollmentForm, ip_address: str | None
) -> Enrollment:
    try:
        with _write_guard(db):
            student = db.get(Student, data.student_id)
            course = db.get(Course, data.course_id)
            class_group = db.get(CourseClass, data.class_id)
            _validate_enrollment_target(
                db, student=student, course=course, class_group=class_group
            )
            override = _ensure_vacancy(
                db,
                class_group,
                override_justification=data.override_justification,
            )
            _ensure_no_duplicate(db, data.student_id, data.class_id)

            enrollment = Enrollment(
                student_id=student.id,
                course_id=course.id,
                class_id=class_group.id,
                enrollment_date=data.enrollment_date,
                start_date=data.start_date,
                contracted_value_cents=data.contracted_value_cents,
                discount_type=data.discount_type,
                discount_percent_bp=data.discount_percent_bp,
                discount_cents=data.discount_cents,
                final_value_cents=data.final_value_cents,
                due_day=data.due_day,
                status=STATUS_ACTIVE,
                notes=data.notes,
            )
            db.add(enrollment)
            try:
                db.flush()
            except IntegrityError as exc:
                raise DomainError(
                    "Não foi possível matricular: já existe matrícula ativa "
                    "para este aluno nesta turma."
                ) from exc

            _open_class_period(db, enrollment, class_group.id, data.start_date)
            _open_status_period(db, enrollment, STATUS_ACTIVE, data.start_date)
            changes = _initial_changes(enrollment, student, course, class_group)
            if override:
                changes.append(
                    _change(
                        "capacity_override",
                        "Exceção de capacidade",
                        None,
                        data.override_justification,
                    )
                )
            _record_history(
                db,
                enrollment,
                source="create",
                changes=changes,
                justification=data.override_justification if override else None,
                to_status=STATUS_ACTIVE,
                ip_address=ip_address,
            )
            audit_service.record(
                db,
                action="enrollment.create",
                entity="enrollment",
                entity_id=str(enrollment.id),
                details={
                    "student_id": student.id,
                    "class_id": class_group.id,
                    "final_value_cents": enrollment.final_value_cents,
                    "capacity_override": override,
                },
                ip_address=ip_address,
                commit=False,
            )
    except IntegrityError as exc:
        raise DomainError(
            "Não foi possível salvar a matrícula. Verifique os dados e as vagas."
        ) from exc
    return enrollment


def update_enrollment(
    db: Session,
    enrollment_id: int,
    data: EnrollmentEditForm,
    ip_address: str | None,
) -> list[dict[str, str]]:
    with _write_guard(db):
        enrollment = db.get(Enrollment, enrollment_id)
        if enrollment is None:
            raise DomainError("Matrícula não encontrada.")
        if enrollment.status in TERMINAL_STATUSES:
            raise DomainError(
                "Matrícula cancelada ou concluída não pode ter os dados alterados."
            )

        changes = _update_changes(enrollment, data)
        if not changes:
            return []

        start_changed = enrollment.start_date != data.start_date
        enrollment.start_date = data.start_date
        enrollment.contracted_value_cents = data.contracted_value_cents
        enrollment.discount_type = data.discount_type
        enrollment.discount_percent_bp = data.discount_percent_bp
        enrollment.discount_cents = data.discount_cents
        enrollment.final_value_cents = data.final_value_cents
        enrollment.due_day = data.due_day
        enrollment.notes = data.notes
        if start_changed:
            _shift_initial_periods(db, enrollment, data.start_date)

        _record_history(
            db,
            enrollment,
            source="update",
            changes=changes,
            justification=data.justification,
            ip_address=ip_address,
        )
        audit_service.record(
            db,
            action="enrollment.update",
            entity="enrollment",
            entity_id=str(enrollment.id),
            details={"fields": [change["field"] for change in changes]},
            ip_address=ip_address,
            commit=False,
        )
    return changes


def change_status(
    db: Session,
    enrollment_id: int,
    target_status: str,
    justification: str | None,
    ip_address: str | None,
) -> Enrollment:
    if target_status not in STATUSES:
        raise DomainError("Situação de matrícula inválida.")

    with _write_guard(db):
        enrollment = db.get(Enrollment, enrollment_id)
        if enrollment is None:
            raise DomainError("Matrícula não encontrada.")

        previous = enrollment.status
        if not can_transition(previous, target_status):
            raise DomainError(
                f"Não é permitido alterar a matrícula de "
                f"{status_label(previous)} para {status_label(target_status)}."
            )
        if target_status in JUSTIFICATION_REQUIRED_FOR and not (justification or "").strip():
            raise DomainError(
                f"Informe a justificativa para alterar a matrícula para "
                f"{status_label(target_status)}."
            )

        if target_status == STATUS_ACTIVE:
            student = db.get(Student, enrollment.student_id)
            course = db.get(Course, enrollment.course_id)
            class_group = db.get(CourseClass, enrollment.class_id)
            _validate_enrollment_target(
                db, student=student, course=course, class_group=class_group
            )
            _ensure_vacancy(db, class_group, exclude_enrollment_id=enrollment.id)
            _ensure_no_duplicate(
                db,
                enrollment.student_id,
                enrollment.class_id,
                exclude_id=enrollment.id,
            )

        enrollment.status = target_status
        effective = today_sao_paulo()
        _close_status_periods(db, enrollment, effective)
        _open_status_period(db, enrollment, target_status, effective)
        if target_status in TERMINAL_STATUSES:
            _close_class_periods(db, enrollment, effective)
        _record_history(
            db,
            enrollment,
            source="status",
            changes=[],
            justification=justification,
            from_status=previous,
            to_status=target_status,
            ip_address=ip_address,
        )
        audit_service.record(
            db,
            action="enrollment.status",
            entity="enrollment",
            entity_id=str(enrollment.id),
            details={"from": previous, "to": target_status},
            ip_address=ip_address,
            commit=False,
        )
    return enrollment


def transfer_enrollment(
    db: Session, enrollment_id: int, data: TransferForm, ip_address: str | None
) -> Enrollment:
    with _write_guard(db):
        enrollment = db.get(Enrollment, enrollment_id)
        if enrollment is None:
            raise DomainError("Matrícula não encontrada.")
        if enrollment.status != STATUS_ACTIVE:
            raise DomainError("Somente matrícula ativa pode ser transferida.")

        target = db.get(CourseClass, data.class_id)
        if target is None:
            raise DomainError("A turma de destino não existe.")
        if target.id == enrollment.class_id:
            raise DomainError("Selecione uma turma diferente da atual.")
        if target.course_id != enrollment.course_id:
            raise DomainError("A turma de destino deve pertencer ao mesmo curso.")
        if not target.active:
            raise DomainError("A turma de destino está inativa.")
        if data.transfer_date < enrollment.start_date:
            raise DomainError(
                "A data da transferência não pode ser anterior ao início da matrícula."
            )

        course = db.get(Course, enrollment.course_id)
        if course is None or not course.active:
            raise DomainError("O curso da matrícula está inativo.")
        override = _ensure_vacancy(
            db, target, override_justification=data.override_justification
        )
        _ensure_no_duplicate(
            db,
            enrollment.student_id,
            target.id,
            exclude_id=enrollment.id,
        )

        previous_class = db.get(CourseClass, enrollment.class_id)
        old_name = previous_class.name if previous_class else "—"
        enrollment.class_id = target.id
        _close_class_periods(db, enrollment, data.transfer_date)
        _open_class_period(db, enrollment, target.id, data.transfer_date)
        changes = [
            _change("class_id", "Turma", old_name, target.name),
            _change(
                "transfer_date",
                "Data da transferência",
                "—",
                _date(data.transfer_date),
            ),
        ]
        if override:
            changes.append(
                _change(
                    "capacity_override",
                    "Exceção de capacidade",
                    None,
                    data.override_justification,
                )
            )
        _record_history(
            db,
            enrollment,
            source="transfer",
            changes=changes,
            justification=data.justification,
            from_status=enrollment.status,
            to_status=enrollment.status,
            ip_address=ip_address,
        )
        audit_service.record(
            db,
            action="enrollment.transfer",
            entity="enrollment",
            entity_id=str(enrollment.id),
            details={
                "from_class_id": previous_class.id if previous_class else None,
                "to_class_id": target.id,
                "capacity_override": override,
            },
            ip_address=ip_address,
            commit=False,
        )
    return enrollment
