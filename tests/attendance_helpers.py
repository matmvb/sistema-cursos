"""Fluxos de frequência reutilizados pelos testes da Etapa 6."""

from __future__ import annotations

from typing import Any

from app.database.session import get_session_factory
from app.models import AttendanceSession
from tests.registry_helpers import (
    create_enrollment,
    created_id,
    csrf,
    enrollment_context,
)


def attendance_context(
    client,
    *,
    student_count: int = 1,
    capacity: str = "20",
    start_date: str = "2026-01-10",
) -> dict[str, Any]:
    context = enrollment_context(client, capacity=capacity, student_count=student_count)
    enrollment_ids = [
        created_id(
            create_enrollment(
                client,
                student_id,
                context["course_id"],
                context["class_id"],
                start_date=start_date,
                due_day="10",
            )
        )
        for student_id in context["student_ids"]
    ]
    return {
        **context,
        "enrollment_ids": enrollment_ids,
        "enrollment_id": enrollment_ids[0],
    }


def create_lesson(
    client,
    class_id: int,
    lesson_date: str,
    *,
    start_time: str = "18:00",
    end_time: str = "20:00",
    description: str = "Aula de teste",
    notes: str = "",
    status: str = "scheduled",
):
    return client.post(
        "/frequencia/aulas/nova",
        data={
            "csrf_token": csrf(client),
            "class_id": str(class_id),
            "date": lesson_date,
            "start_time": start_time,
            "end_time": end_time,
            "description": description,
            "notes": notes,
            "status": status,
        },
        follow_redirects=False,
    )


def save_attendance(
    client,
    session_id: int,
    entries: list[dict[str, Any]],
    justification: str = "",
):
    return client.post(
        f"/frequencia/aulas/{session_id}",
        data={
            "csrf_token": csrf(client),
            "student_ids": [str(entry["student_id"]) for entry in entries],
            "statuses": [entry.get("status", "") for entry in entries],
            "notes": [entry.get("notes", "") for entry in entries],
            "justification": justification,
        },
        follow_redirects=False,
    )


def session_record(session_id: int) -> AttendanceSession:
    with get_session_factory()() as session:
        return session.get(AttendanceSession, session_id)
