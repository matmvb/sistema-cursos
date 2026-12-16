"""Regras de negócio dos responsáveis."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.pagination import PER_PAGE, Page, paginate
from app.models import Guardian, Student, StudentGuardian
from app.schemas.cadastros import GuardianForm
from app.services import audit_service
from app.services.errors import DomainError
from app.services.search import digits_contains, status_filter, text_contains


def get_guardian(db: Session, guardian_id: int, *, with_links: bool = False) -> Guardian | None:
    statement = select(Guardian).where(Guardian.id == guardian_id)
    if with_links:
        statement = statement.options(
            selectinload(Guardian.student_links).selectinload(StudentGuardian.student)
        )
    return db.scalar(statement)


def list_guardians(
    db: Session,
    *,
    q: str = "",
    status: str = "all",
    page: int | str | None = 1,
) -> Page:
    conditions = []
    term = (q or "").strip()
    if term:
        searches = [text_contains(Guardian.name, term), text_contains(Guardian.email, term)]
        for column in (Guardian.cpf, Guardian.phone_primary, Guardian.phone_secondary):
            condition = digits_contains(column, term)
            if condition is not None:
                searches.append(condition)
        conditions.append(or_(*searches))

    state = status_filter(Guardian.active, status)
    if state is not None:
        conditions.append(state)

    return paginate(
        db,
        Guardian,
        conditions,
        (func.lower(Guardian.name), Guardian.id),
        page,
        PER_PAGE,
    )


def _ensure_cpf_available(
    db: Session, cpf: str | None, *, exclude_id: int | None = None
) -> None:
    if not cpf:
        return
    statement = select(Guardian.id).where(Guardian.cpf == cpf)
    if exclude_id is not None:
        statement = statement.where(Guardian.id != exclude_id)
    if db.scalar(statement) is not None:
        raise DomainError("Já existe um responsável cadastrado com este CPF.")


def create_guardian(db: Session, data: GuardianForm, ip_address: str | None) -> Guardian:
    _ensure_cpf_available(db, data.cpf)
    guardian = Guardian(**data.model_dump())
    db.add(guardian)
    try:
        db.flush()
        audit_service.record(
            db,
            action="guardian.create",
            entity="guardian",
            entity_id=str(guardian.id),
            details={"name": guardian.name},
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError("Não foi possível salvar o responsável. CPF já cadastrado.") from exc
    return guardian


def update_guardian(
    db: Session, guardian: Guardian, data: GuardianForm, ip_address: str | None
) -> list[str]:
    payload = data.model_dump()
    _ensure_cpf_available(db, data.cpf, exclude_id=guardian.id)
    changed = [
        field for field, value in payload.items() if getattr(guardian, field) != value
    ]
    if not changed:
        return []
    for field, value in payload.items():
        setattr(guardian, field, value)
    try:
        audit_service.record(
            db,
            action="guardian.update",
            entity="guardian",
            entity_id=str(guardian.id),
            details={"fields": changed},
            ip_address=ip_address,
            commit=False,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError("Não foi possível salvar o responsável. CPF já cadastrado.") from exc
    return changed


def set_guardian_active(
    db: Session, guardian: Guardian, active: bool, ip_address: str | None
) -> None:
    if guardian.active == active:
        return
    if not active:
        links = int(
            db.scalar(
                select(func.count())
                .select_from(StudentGuardian)
                .join(Student, StudentGuardian.student_id == Student.id)
                .where(
                    StudentGuardian.guardian_id == guardian.id,
                    Student.active.is_(True),
                )
            )
            or 0
        )
        if links:
            raise DomainError(
                f"Este responsável está vinculado a {links} aluno(s) ativo(s). "
                "Desvincule ou inative os alunos antes de inativá-lo."
            )
    guardian.active = active
    audit_service.record(
        db,
        action="guardian.reactivate" if active else "guardian.deactivate",
        entity="guardian",
        entity_id=str(guardian.id),
        details={"name": guardian.name},
        ip_address=ip_address,
        commit=False,
    )
    db.commit()


def guardian_choices(
    db: Session, *, include_ids: set[int] | None = None
) -> list[Guardian]:
    """Responsáveis ativos; mantém os atuais mesmo se estiverem inativos."""
    statement = select(Guardian).order_by(func.lower(Guardian.name), Guardian.id)
    if include_ids:
        statement = statement.where(
            or_(Guardian.active.is_(True), Guardian.id.in_(include_ids))
        )
    else:
        statement = statement.where(Guardian.active.is_(True))
    return list(db.scalars(statement))


def guardians_of_student(db: Session, student: Student) -> list[Guardian]:
    statement = (
        select(Guardian)
        .join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
        .where(StudentGuardian.student_id == student.id)
        .order_by(func.lower(Guardian.name))
    )
    return list(db.scalars(statement))
