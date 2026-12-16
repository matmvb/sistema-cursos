"""Regras de negócio dos professores."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.pagination import PER_PAGE, Page, paginate
from app.models import CourseClass, Teacher
from app.schemas.cadastros import TeacherForm
from app.services import audit_service
from app.services.errors import DomainError
from app.services.search import digits_contains, status_filter, text_contains


def get_teacher(
    db: Session, teacher_id: int, *, with_classes: bool = False
) -> Teacher | None:
    statement = select(Teacher).where(Teacher.id == teacher_id)
    if with_classes:
        statement = statement.options(
            selectinload(Teacher.classes).selectinload(CourseClass.course)
        )
    return db.scalar(statement)


def list_teachers(
    db: Session,
    *,
    q: str = "",
    status: str = "all",
    page: int | str | None = 1,
) -> Page:
    conditions = []
    term = (q or "").strip()
    if term:
        searches = [text_contains(Teacher.name, term), text_contains(Teacher.email, term)]
        phone = digits_contains(Teacher.phone, term)
        if phone is not None:
            searches.append(phone)
        conditions.append(or_(*searches))

    state = status_filter(Teacher.active, status)
    if state is not None:
        conditions.append(state)

    return paginate(
        db,
        Teacher,
        conditions,
        (func.lower(Teacher.name), Teacher.id),
        page,
        PER_PAGE,
    )


def create_teacher(db: Session, data: TeacherForm, ip_address: str | None) -> Teacher:
    teacher = Teacher(**data.model_dump())
    db.add(teacher)
    db.flush()
    audit_service.record(
        db,
        action="teacher.create",
        entity="teacher",
        entity_id=str(teacher.id),
        details={"name": teacher.name},
        ip_address=ip_address,
        commit=False,
    )
    db.commit()
    return teacher


def update_teacher(
    db: Session, teacher: Teacher, data: TeacherForm, ip_address: str | None
) -> list[str]:
    payload = data.model_dump()
    changed = [
        field for field, value in payload.items() if getattr(teacher, field) != value
    ]
    if not changed:
        return []
    for field, value in payload.items():
        setattr(teacher, field, value)
    audit_service.record(
        db,
        action="teacher.update",
        entity="teacher",
        entity_id=str(teacher.id),
        details={"fields": changed},
        ip_address=ip_address,
        commit=False,
    )
    db.commit()
    return changed


def set_teacher_active(
    db: Session, teacher: Teacher, active: bool, ip_address: str | None
) -> None:
    if teacher.active == active:
        return
    if not active:
        classes = int(
            db.scalar(
                select(func.count())
                .select_from(CourseClass)
                .where(
                    CourseClass.teacher_id == teacher.id,
                    CourseClass.active.is_(True),
                )
            )
            or 0
        )
        if classes:
            raise DomainError(
                f"Este professor está vinculado a {classes} turma(s) ativa(s). "
                "Altere as turmas antes de inativá-lo."
            )
    teacher.active = active
    audit_service.record(
        db,
        action="teacher.reactivate" if active else "teacher.deactivate",
        entity="teacher",
        entity_id=str(teacher.id),
        details={"name": teacher.name},
        ip_address=ip_address,
        commit=False,
    )
    db.commit()


def teacher_choices(
    db: Session, *, include_ids: set[int] | None = None
) -> list[Teacher]:
    statement = select(Teacher).order_by(func.lower(Teacher.name), Teacher.id)
    if include_ids:
        statement = statement.where(
            or_(Teacher.active.is_(True), Teacher.id.in_(include_ids))
        )
    else:
        statement = statement.where(Teacher.active.is_(True))
    return list(db.scalars(statement))
