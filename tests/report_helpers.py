"""Dados fictícios reutilizados pelos testes da Etapa 7."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.core.finance import competence_text, previous_months, today_sao_paulo
from tests.registry_helpers import (
    create_class,
    create_course,
    create_enrollment,
    create_guardian,
    create_student,
    create_teacher,
    created_id,
)

TODAY = today_sao_paulo()


def past_competence(offset: int = 1) -> str:
    return competence_text(*previous_months(TODAY, offset + 1)[0])


def future_competence(offset: int = 1) -> str:
    index = TODAY.year * 12 + (TODAY.month - 1) + offset
    year, month = divmod(index, 12)
    return competence_text(year, month + 1)


def make_context(
    client,
    suffix: str = "A",
    *,
    capacity: str = "20",
    start_date: str = "2026-01-10",
    contracted: str = "300,00",
    due_day: str = "10",
) -> dict[str, Any]:
    guardian_id = created_id(
        create_guardian(
            client,
            name=f"Responsável {suffix}",
            cpf="",
            email=f"responsavel.{suffix.lower()}@example.com",
        )
    )
    student_id = created_id(
        create_student(
            client,
            [guardian_id],
            name=f"Aluno {suffix}",
            cpf="",
            email=f"aluno.{suffix.lower()}@example.com",
        )
    )
    teacher_id = created_id(
        create_teacher(
            client,
            name=f"Professor {suffix}",
            email=f"professor.{suffix.lower()}@example.com",
        )
    )
    course_id = created_id(
        create_course(
            client,
            name=f"Curso {suffix}",
            default_price_cents="R$ 300,00",
        )
    )
    class_id = created_id(
        create_class(
            client,
            course_id,
            teacher_id,
            name=f"Turma {suffix}",
            capacity=capacity,
        )
    )
    enrollment_id = created_id(
        create_enrollment(
            client,
            student_id,
            course_id,
            class_id,
            start_date=start_date,
            due_day=due_day,
            contracted_value_cents=contracted,
        )
    )
    return {
        "guardian_id": guardian_id,
        "student_id": student_id,
        "teacher_id": teacher_id,
        "course_id": course_id,
        "class_id": class_id,
        "enrollment_id": enrollment_id,
    }


def add_student(client, context: dict[str, Any], label: str) -> dict[str, Any]:
    student_id = created_id(
        create_student(
            client,
            [context["guardian_id"]],
            name=f"Aluno {label}",
            cpf="",
            email=f"aluno.{label.lower()}@example.com",
        )
    )
    enrollment_id = created_id(
        create_enrollment(
            client,
            student_id,
            context["course_id"],
            context["class_id"],
            start_date="2026-01-10",
            due_day="10",
            contracted_value_cents="300,00",
        )
    )
    return {
        **context,
        "student_id": student_id,
        "enrollment_id": enrollment_id,
    }


def competence_label(value: str) -> str:
    year, month = value.split("-")
    return f"{month}/{year}"


def date_br(value: date) -> str:
    return value.strftime("%d/%m/%Y")
