"""Regras de negócio dos alunos e dos vínculos com responsáveis."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.concurrency import capacity_lock
from app.core.enrollment import BLOCKING_STATUSES
from app.core.pagination import PER_PAGE, Page, paginate
from app.models import Enrollment, Guardian, Student, StudentGuardian
from app.schemas.cadastros import StudentForm
from app.services import audit_service
from app.services.errors import DomainError
from app.services.search import digits_contains, status_filter, text_contains


def get_student(db: Session, student_id: int, *, with_links: bool = False) -> Student | None:
    statement = select(Student).where(Student.id == student_id)
    if with_links:
        statement = statement.options(
            selectinload(Student.guardian_links).selectinload(StudentGuardian.guardian)
        )
    return db.scalar(statement)


def list_students(
    db: Session,
    *,
    q: str = "",
    status: str = "all",
    page: int | str | None = 1,
) -> Page:
    conditions = []
    term = (q or "").strip()
    if term:
        searches = [text_contains(Student.name, term), text_contains(Student.email, term)]
        for column in (Student.cpf, Student.phone):
            condition = digits_contains(column, term)
            if condition is not None:
                searches.append(condition)
        guardian_ids = (
            select(StudentGuardian.student_id)
            .join(Guardian, StudentGuardian.guardian_id == Guardian.id)
            .where(text_contains(Guardian.name, term))
        )
        searches.append(Student.id.in_(guardian_ids))
        conditions.append(or_(*searches))

    state = status_filter(Student.active, status)
    if state is not None:
        conditions.append(state)

    return paginate(
        db,
        Student,
        conditions,
        (func.lower(Student.name), Student.id),
        page,
        PER_PAGE,
        options=(
            selectinload(Student.guardian_links).selectinload(StudentGuardian.guardian),
        ),
    )


def _ensure_cpf_available(
    db: Session, cpf: str | None, *, exclude_id: int | None = None
) -> None:
    if not cpf:
        return
    statement = select(Student.id).where(Student.cpf == cpf)
    if exclude_id is not None:
        statement = statement.where(Student.id != exclude_id)
    if db.scalar(statement) is not None:
        raise DomainError("Já existe um aluno cadastrado com este CPF.")


def _load_guardians(
    db: Session, guardian_ids: list[int], *, existing_ids: set[int] | None = None
) -> list[Guardian]:
    existing = existing_ids or set()
    found = {
        guardian.id: guardian
        for guardian in db.scalars(select(Guardian).where(Guardian.id.in_(guardian_ids)))
    }
    missing = [guardian_id for guardian_id in guardian_ids if guardian_id not in found]
    if missing:
        raise DomainError("Um ou mais responsáveis selecionados não existem mais.")
    for guardian_id in guardian_ids:
        guardian = found[guardian_id]
        if not guardian.active and guardian_id not in existing:
            raise DomainError(
                f"O responsável {guardian.name} está inativo e não pode ser vinculado."
            )
    return [found[guardian_id] for guardian_id in guardian_ids]


def _add_links(student: Student, guardian_ids: list[int], financial_id: int | None) -> None:
    for guardian_id in guardian_ids:
        student.guardian_links.append(
            StudentGuardian(
                student_id=student.id,
                guardian_id=guardian_id,
                is_financial=guardian_id == financial_id,
            )
        )


def create_student(db: Session, data: StudentForm, ip_address: str | None) -> Student:
    _ensure_cpf_available(db, data.cpf)
    _load_guardians(db, data.guardian_ids)
    values = data.model_dump(exclude={"guardian_ids", "financial_guardian_id"})
    student = Student(**values)
    db.add(student)
    try:
        db.flush()
        _add_links(student, data.guardian_ids, data.financial_guardian_id)
        audit_service.record(
            db,
            action="student.create",
            entity="student",
            entity_id=str(student.id),
            details={
                "name": student.name,
                "guardian_ids": data.guardian_ids,
                "financial_guardian_id": data.financial_guardian_id,
            },
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError("Não foi possível salvar o aluno. CPF já cadastrado.") from exc
    db.refresh(student)
    return student


def update_student(
    db: Session, student: Student, data: StudentForm, ip_address: str | None
) -> list[str]:
    _ensure_cpf_available(db, data.cpf, exclude_id=student.id)
    existing_ids = {link.guardian_id for link in student.guardian_links}
    _load_guardians(db, data.guardian_ids, existing_ids=existing_ids)

    values = data.model_dump(exclude={"guardian_ids", "financial_guardian_id"})
    changed = [
        field for field, value in values.items() if getattr(student, field) != value
    ]

    current_financial = (
        student.financial_link.guardian_id if student.financial_link else None
    )
    links_changed = (
        set(data.guardian_ids) != existing_ids
        or current_financial != data.financial_guardian_id
    )
    if not changed and not links_changed:
        return []

    for field, value in values.items():
        setattr(student, field, value)

    if links_changed:
        for link in list(student.guardian_links):
            db.delete(link)
        db.flush()
        _add_links(student, data.guardian_ids, data.financial_guardian_id)

    try:
        audit_service.record(
            db,
            action="student.update",
            entity="student",
            entity_id=str(student.id),
            details={
                "fields": changed,
                "guardian_ids": data.guardian_ids,
                "financial_guardian_id": data.financial_guardian_id,
            },
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError("Não foi possível salvar o aluno. CPF já cadastrado.") from exc
    db.refresh(student)
    return changed


def set_student_active(
    db: Session, student: Student, active: bool, ip_address: str | None
) -> None:
    student_id = student.id
    with capacity_lock:
        db.rollback()
        student = db.get(Student, student_id)
        if student is None:
            raise DomainError("O aluno não existe mais.")
        if student.active == active:
            db.rollback()
            return
        if not active:
            enrollments = int(
                db.scalar(
                    select(func.count())
                    .select_from(Enrollment)
                    .where(
                        Enrollment.student_id == student.id,
                        Enrollment.status.in_(BLOCKING_STATUSES),
                    )
                )
                or 0
            )
            if enrollments:
                raise DomainError(
                    f"Este aluno possui {enrollments} matrícula(s) ativa(s) ou "
                    "suspensa(s). Cancele ou transfira as matrículas antes de inativá-lo."
                )
        student.active = active
        audit_service.record(
            db,
            action="student.reactivate" if active else "student.deactivate",
            entity="student",
            entity_id=str(student.id),
            details={"name": student.name},
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
