"""Fluxos de cadastro reutilizados pelos testes da Etapa 3."""

from __future__ import annotations

from typing import Any

from tests.helpers import extract_meta_csrf

DEFAULT_GUARDIAN = {
    "name": "Maria da Silva",
    "cpf": "529.982.247-25",
    "rg": "12.345.678-9",
    "birth_date": "1985-04-12",
    "phone_primary": "(11) 98888-7777",
    "phone_secondary": "",
    "whatsapp": "(11) 98888-7777",
    "email": "maria@example.com",
    "cep": "01001-000",
    "street": "Rua das Flores",
    "number": "100",
    "complement": "",
    "district": "Centro",
    "city": "São Paulo",
    "state": "SP",
    "notes": "",
}

DEFAULT_TEACHER = {
    "name": "João Professor",
    "phone": "(11) 97777-6666",
    "email": "joao.professor@example.com",
    "notes": "",
}

DEFAULT_COURSE = {
    "name": "Informática Básica",
    "description": "Curso de informática",
    "workload_hours": "40",
    "duration_months": "6",
    "default_price_cents": "R$ 350,00",
}


def csrf(client) -> str:
    return extract_meta_csrf(client.get("/").text)


def _post(client, path: str, data: dict[str, Any]):
    payload = {"csrf_token": csrf(client), **data}
    return client.post(path, data=payload, follow_redirects=False)


def create_guardian(client, **overrides):
    data = {**DEFAULT_GUARDIAN, **overrides}
    return _post(client, "/responsaveis/novo", data)


def create_teacher(client, **overrides):
    data = {**DEFAULT_TEACHER, **overrides}
    return _post(client, "/professores/novo", data)


def create_course(client, **overrides):
    data = {**DEFAULT_COURSE, **overrides}
    return _post(client, "/cursos/novo", data)


def create_class(client, course_id: int, teacher_id: int | None = None, **overrides):
    data = {
        "name": "Turma A — Manhã",
        "course_id": str(course_id),
        "teacher_id": str(teacher_id) if teacher_id else "",
        "weekdays": ["1", "3", "5"],
        "start_time": "18:00",
        "end_time": "20:00",
        "start_date": "2026-02-01",
        "end_date": "2026-12-15",
        "capacity": "20",
        "notes": "",
        **overrides,
    }
    return _post(client, "/turmas/nova", data)


def create_student(
    client,
    guardian_ids: list[int],
    financial_id: int | None = None,
    **overrides,
):
    if financial_id is None:
        financial_id = guardian_ids[0]
    data = {
        "name": "Ana Aluna",
        "cpf": "",
        "birth_date": "2012-08-20",
        "phone": "(11) 95555-4444",
        "email": "ana@example.com",
        "cep": "",
        "street": "",
        "number": "",
        "complement": "",
        "district": "",
        "city": "",
        "state": "",
        "notes": "",
        "guardian_ids": [str(value) for value in guardian_ids],
        "financial_guardian_id": str(financial_id),
        **overrides,
    }
    return _post(client, "/alunos/novo", data)


def create_enrollment(
    client,
    student_id: int,
    course_id: int,
    class_id: int,
    **overrides,
):
    data = {
        "student_id": str(student_id),
        "course_id": str(course_id),
        "class_id": str(class_id),
        "enrollment_date": "2026-12-08",
        "start_date": "2027-01-10",
        "contracted_value_cents": "350,00",
        "discount_type": "fixed",
        "discount_value": "0,00",
        "due_day": "10",
        "notes": "",
        "override_justification": "",
        **overrides,
    }
    return _post(client, "/matriculas/nova", data)


def change_enrollment_status(
    client,
    enrollment_id: int,
    status: str,
    justification: str = "",
):
    return _post(
        client,
        f"/matriculas/{enrollment_id}/situacao",
        {"status": status, "justification": justification},
    )


def transfer_enrollment(
    client,
    enrollment_id: int,
    class_id: int,
    justification: str = "Transferência solicitada pelo responsável",
    **overrides,
):
    return _post(
        client,
        f"/matriculas/{enrollment_id}/transferir",
        {
            "class_id": str(class_id),
            "transfer_date": "2027-01-11",
            "justification": justification,
            "override_justification": "",
            **overrides,
        },
    )


def enrollment_context(
    client,
    *,
    capacity: str = "20",
    student_count: int = 1,
    class_name: str = "Turma A — Manhã",
):
    guardian_id = created_id(create_guardian(client))
    student_ids = [
        created_id(
            create_student(
                client,
                [guardian_id],
                name=f"Aluno {index}",
                birth_date="2012-08-20",
            )
        )
        for index in range(1, student_count + 1)
    ]
    course_id = created_id(create_course(client))
    class_id = created_id(
        create_class(client, course_id, name=class_name, capacity=capacity)
    )
    return {
        "guardian_id": guardian_id,
        "student_ids": student_ids,
        "student_id": student_ids[0],
        "course_id": course_id,
        "class_id": class_id,
    }


def created_id(response) -> int:
    assert response.status_code == 303, response.text[:500]
    location = response.headers.get("location", "")
    return int(location.rstrip("/").rsplit("/", 1)[-1])


def post_action(client, path: str, csrf_token: str | None = None):
    return client.post(
        path,
        data={"csrf_token": csrf_token if csrf_token is not None else csrf(client)},
        follow_redirects=False,
    )
