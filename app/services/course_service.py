"""Regras de negócio dos cursos."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.pagination import PER_PAGE, Page, paginate
from app.models import Course, CourseClass
from app.schemas.cadastros import CourseForm
from app.services import audit_service
from app.services.errors import DomainError
from app.services.search import status_filter, text_contains


def get_course(
    db: Session, course_id: int, *, with_classes: bool = False
) -> Course | None:
    statement = select(Course).where(Course.id == course_id)
    if with_classes:
        statement = statement.options(
            selectinload(Course.classes).selectinload(CourseClass.teacher)
        )
    return db.scalar(statement)


def list_courses(
    db: Session,
    *,
    q: str = "",
    status: str = "all",
    page: int | str | None = 1,
) -> Page:
    conditions = []
    term = (q or "").strip()
    if term:
        conditions.append(
            or_(
                text_contains(Course.name, term),
                text_contains(Course.description, term),
            )
        )

    state = status_filter(Course.active, status)
    if state is not None:
        conditions.append(state)

    return paginate(
        db,
        Course,
        conditions,
        (func.lower(Course.name), Course.id),
        page,
        PER_PAGE,
    )


def _ensure_name_available(
    db: Session, name: str, *, exclude_id: int | None = None
) -> None:
    statement = select(Course.id).where(func.lower(Course.name) == name.lower())
    if exclude_id is not None:
        statement = statement.where(Course.id != exclude_id)
    if db.scalar(statement) is not None:
        raise DomainError("Já existe um curso com este nome.")


def create_course(db: Session, data: CourseForm, ip_address: str | None) -> Course:
    _ensure_name_available(db, data.name)
    course = Course(**data.model_dump())
    db.add(course)
    try:
        db.flush()
        audit_service.record(
            db,
            action="course.create",
            entity="course",
            entity_id=str(course.id),
            details={"name": course.name},
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError("Já existe um curso com este nome.") from exc
    return course


def update_course(
    db: Session, course: Course, data: CourseForm, ip_address: str | None
) -> list[str]:
    _ensure_name_available(db, data.name, exclude_id=course.id)
    payload = data.model_dump()
    changed = [
        field for field, value in payload.items() if getattr(course, field) != value
    ]
    if not changed:
        return []
    for field, value in payload.items():
        setattr(course, field, value)
    try:
        audit_service.record(
            db,
            action="course.update",
            entity="course",
            entity_id=str(course.id),
            details={"fields": changed},
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError("Já existe um curso com este nome.") from exc
    return changed


def set_course_active(
    db: Session, course: Course, active: bool, ip_address: str | None
) -> None:
    if course.active == active:
        return
    if not active:
        classes = int(
            db.scalar(
                select(func.count())
                .select_from(CourseClass)
                .where(
                    CourseClass.course_id == course.id,
                    CourseClass.active.is_(True),
                )
            )
            or 0
        )
        if classes:
            raise DomainError(
                f"Este curso possui {classes} turma(s) ativa(s) vinculada(s). "
                "Inative ou remova as turmas antes de inativar o curso."
            )
    course.active = active
    audit_service.record(
        db,
        action="course.reactivate" if active else "course.deactivate",
        entity="course",
        entity_id=str(course.id),
        details={"name": course.name},
        ip_address=ip_address,
        commit=False,
    )
    db.commit()


def course_choices(
    db: Session, *, include_ids: set[int] | None = None
) -> list[Course]:
    statement = select(Course).order_by(func.lower(Course.name), Course.id)
    if include_ids:
        statement = statement.where(
            or_(Course.active.is_(True), Course.id.in_(include_ids))
        )
    else:
        statement = statement.where(Course.active.is_(True))
    return list(db.scalars(statement))
