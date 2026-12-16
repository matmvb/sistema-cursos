"""Regras de negócio das turmas."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.concurrency import capacity_lock
from app.core.enrollment import BLOCKING_STATUSES, STATUS_ACTIVE
from app.core.pagination import PER_PAGE, Page, paginate
from app.models import Course, CourseClass, Enrollment, Teacher
from app.schemas.cadastros import ClassForm
from app.schemas.common import weekdays_to_mask
from app.services import audit_service
from app.services.errors import DomainError
from app.services.search import status_filter, text_contains


def get_class(db: Session, class_id: int) -> CourseClass | None:
    statement = (
        select(CourseClass)
        .where(CourseClass.id == class_id)
        .options(
            selectinload(CourseClass.course),
            selectinload(CourseClass.teacher),
        )
    )
    return db.scalar(statement)


def list_classes(
    db: Session,
    *,
    q: str = "",
    status: str = "all",
    course_id: int | None = None,
    page: int | str | None = 1,
) -> Page:
    conditions = []
    term = (q or "").strip()
    if term:
        searches = [text_contains(CourseClass.name, term)]
        course_ids = select(Course.id).where(text_contains(Course.name, term))
        searches.append(CourseClass.course_id.in_(course_ids))
        teacher_ids = select(Teacher.id).where(text_contains(Teacher.name, term))
        searches.append(CourseClass.teacher_id.in_(teacher_ids))
        conditions.append(or_(*searches))

    state = status_filter(CourseClass.active, status)
    if state is not None:
        conditions.append(state)

    if course_id is not None:
        conditions.append(CourseClass.course_id == course_id)

    return paginate(
        db,
        CourseClass,
        conditions,
        (func.lower(CourseClass.name), CourseClass.id),
        page,
        PER_PAGE,
        options=(
            selectinload(CourseClass.course),
            selectinload(CourseClass.teacher),
        ),
    )


def _validate_references(
    db: Session, course_id: int, teacher_id: int | None
) -> tuple[Course, Teacher | None]:
    course = db.get(Course, course_id)
    if course is None:
        raise DomainError("O curso selecionado não existe.")
    if not course.active:
        raise DomainError("O curso selecionado está inativo.")

    teacher: Teacher | None = None
    if teacher_id is not None:
        teacher = db.get(Teacher, teacher_id)
        if teacher is None:
            raise DomainError("O professor selecionado não existe.")
        if not teacher.active:
            raise DomainError("O professor selecionado está inativo.")
    return course, teacher


def create_class(db: Session, data: ClassForm, ip_address: str | None) -> CourseClass:
    course, teacher = _validate_references(db, data.course_id, data.teacher_id)
    class_group = CourseClass(
        **data.model_dump(exclude={"weekdays"}),
        weekdays=weekdays_to_mask(data.weekdays),
    )
    db.add(class_group)
    db.flush()
    audit_service.record(
        db,
        action="class.create",
        entity="class",
        entity_id=str(class_group.id),
        details={"name": class_group.name, "course_id": course.id},
        ip_address=ip_address,
        commit=False,
    )
    db.commit()
    return class_group


def _active_enrollment_count(db: Session, class_id: int) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(Enrollment)
            .where(
                Enrollment.class_id == class_id,
                Enrollment.status == STATUS_ACTIVE,
            )
        )
        or 0
    )


def _blocking_enrollment_count(db: Session, class_id: int) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(Enrollment)
            .where(
                Enrollment.class_id == class_id,
                Enrollment.status.in_(BLOCKING_STATUSES),
            )
        )
        or 0
    )


def update_class(
    db: Session, class_group: CourseClass, data: ClassForm, ip_address: str | None
) -> list[str]:
    class_id = class_group.id
    with capacity_lock:
        db.rollback()
        class_group = db.get(CourseClass, class_id)
        if class_group is None:
            raise DomainError("A turma não existe mais.")

        _validate_references(db, data.course_id, data.teacher_id)
        values = data.model_dump(exclude={"weekdays"})
        values["weekdays"] = weekdays_to_mask(data.weekdays)

        if data.course_id != class_group.course_id:
            history = int(
                db.scalar(
                    select(func.count())
                    .select_from(Enrollment)
                    .where(Enrollment.class_id == class_group.id)
                )
                or 0
            )
            if history:
                raise DomainError(
                    "Não é possível alterar o curso de uma turma que possui "
                    "matrículas registradas."
                )

        active = _active_enrollment_count(db, class_group.id)
        if data.capacity != class_group.capacity and data.capacity < active:
            raise DomainError(
                f"A capacidade não pode ser menor que as {active} matrícula(s) "
                "ativa(s) nesta turma."
            )

        changed = [
            field
            for field, value in values.items()
            if getattr(class_group, field) != value
        ]
        if not changed:
            db.rollback()
            return []
        for field, value in values.items():
            setattr(class_group, field, value)
        audit_service.record(
            db,
            action="class.update",
            entity="class",
            entity_id=str(class_group.id),
            details={"fields": changed},
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
    return changed


def set_class_active(
    db: Session, class_group: CourseClass, active: bool, ip_address: str | None
) -> None:
    class_id = class_group.id
    with capacity_lock:
        db.rollback()
        class_group = db.get(CourseClass, class_id)
        if class_group is None:
            raise DomainError("A turma não existe mais.")
        if class_group.active == active:
            db.rollback()
            return
        if not active:
            enrollments = _blocking_enrollment_count(db, class_group.id)
            if enrollments:
                raise DomainError(
                    f"Esta turma possui {enrollments} matrícula(s) ativa(s) ou "
                    "suspensa(s). Cancele ou transfira as matrículas antes de inativá-la."
                )
        else:
            course = db.get(Course, class_group.course_id)
            if course is None or not course.active:
                raise DomainError(
                    "O curso desta turma está inativo. Reative o curso antes da turma."
                )
        class_group.active = active
        audit_service.record(
            db,
            action="class.reactivate" if active else "class.deactivate",
            entity="class",
            entity_id=str(class_group.id),
            details={"name": class_group.name},
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
