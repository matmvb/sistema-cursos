"""Testes de CRUD, horários, capacidade e exclusão lógica de turmas."""

from __future__ import annotations

from app.database.session import get_session_factory
from app.models import AuditLog, CourseClass
from tests.registry_helpers import (
    create_class,
    create_course,
    create_teacher,
    created_id,
    csrf,
    post_action,
)


def test_create_class_with_weekdays_and_times(admin_client):
    course_id = created_id(create_course(admin_client))
    teacher_id = created_id(create_teacher(admin_client))
    class_id = created_id(create_class(admin_client, course_id, teacher_id))

    with get_session_factory()() as session:
        class_group = session.get(CourseClass, class_id)
        assert class_group.name == "Turma A — Manhã"
        assert class_group.weekdays == 1 + 4 + 16  # seg, qua, sex
        assert class_group.start_time.strftime("%H:%M") == "18:00"
        assert class_group.end_time.strftime("%H:%M") == "20:00"
        assert class_group.capacity == 20
        assert class_group.active is True
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "class.create" in actions

    detail = admin_client.get(f"/turmas/{class_id}")
    assert detail.status_code == 200
    assert "Seg, Qua, Sex" in detail.text
    assert "18:00 às 20:00" in detail.text
    assert "20 vagas" in detail.text


def test_class_allows_no_teacher(admin_client):
    course_id = created_id(create_course(admin_client))
    class_id = created_id(create_class(admin_client, course_id, teacher_id=None))
    assert admin_client.get(f"/turmas/{class_id}").status_code == 200


def test_class_rejects_end_time_before_start(admin_client):
    course_id = created_id(create_course(admin_client))
    response = create_class(admin_client, course_id, start_time="20:00", end_time="19:00")
    assert response.status_code == 400
    assert "posterior ao de início" in response.text


def test_class_rejects_equal_times(admin_client):
    course_id = created_id(create_course(admin_client))
    response = create_class(admin_client, course_id, start_time="18:00", end_time="18:00")
    assert response.status_code == 400
    assert "posterior ao de início" in response.text


def test_class_capacity_must_be_positive(admin_client):
    course_id = created_id(create_course(admin_client))
    zero = create_class(admin_client, course_id, capacity="0")
    assert zero.status_code == 400
    assert "maior ou igual a 1" in zero.text

    too_large = create_class(admin_client, course_id, capacity="5001")
    assert too_large.status_code == 400
    assert "menor ou igual a 5000" in too_large.text


def test_class_rejects_inverted_dates(admin_client):
    course_id = created_id(create_course(admin_client))
    response = create_class(
        admin_client,
        course_id,
        start_date="2026-12-01",
        end_date="2026-01-01",
    )
    assert response.status_code == 400
    assert "data de término" in response.text.lower()


def test_class_requires_weekdays_and_course(admin_client):
    course_id = created_id(create_course(admin_client))
    no_weekdays = create_class(admin_client, course_id, weekdays=[])
    assert no_weekdays.status_code == 400
    assert "pelo menos um dia" in no_weekdays.text

    no_course = admin_client.post(
        "/turmas/nova",
        data={
            "csrf_token": csrf(admin_client),
            "name": "Turma sem curso",
            "course_id": "",
            "teacher_id": "",
            "weekdays": ["1"],
            "start_time": "18:00",
            "end_time": "20:00",
            "capacity": "20",
        },
        follow_redirects=False,
    )
    assert no_course.status_code == 400
    assert "Informe curso" in no_course.text or "curso" in no_course.text.lower()


def test_class_requires_active_course(admin_client):
    course_id = created_id(create_course(admin_client))
    assert post_action(admin_client, f"/cursos/{course_id}/inativar").status_code == 303
    response = create_class(admin_client, course_id)
    assert response.status_code == 400
    assert "curso selecionado está inativo" in response.text


def test_class_edit_updates_schedule_and_capacity(admin_client):
    course_id = created_id(create_course(admin_client))
    class_id = created_id(create_class(admin_client, course_id))

    response = admin_client.post(
        f"/turmas/{class_id}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "name": "Turma B — Noite",
            "course_id": str(course_id),
            "teacher_id": "",
            "weekdays": ["2", "4"],
            "start_time": "19:00",
            "end_time": "21:30",
            "start_date": "2026-03-01",
            "end_date": "2026-11-30",
            "capacity": "30",
            "notes": "Alterada",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    with get_session_factory()() as session:
        class_group = session.get(CourseClass, class_id)
        assert class_group.name == "Turma B — Noite"
        assert class_group.weekdays == 2 + 8
        assert class_group.capacity == 30
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "class.update" in actions


def test_class_search_and_course_filter(admin_client):
    first_course = created_id(create_course(admin_client))
    second_course = created_id(create_course(admin_client, name="Excel Avançado"))
    created_id(create_class(admin_client, first_course, name="Turma Informática"))
    created_id(create_class(admin_client, second_course, name="Turma Excel"))

    by_name = admin_client.get("/turmas?q=Excel")
    assert "Turma Excel" in by_name.text
    assert "Turma Informática" not in by_name.text

    by_course = admin_client.get(f"/turmas?course_id={first_course}")
    assert "Turma Informática" in by_course.text
    assert "Turma Excel" not in by_course.text


def test_class_deactivate_reactivate(admin_client):
    course_id = created_id(create_course(admin_client))
    class_id = created_id(create_class(admin_client, course_id))

    assert post_action(admin_client, f"/turmas/{class_id}/inativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(CourseClass, class_id).active is False
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "class.deactivate" in actions

    assert post_action(admin_client, f"/turmas/{class_id}/reativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(CourseClass, class_id).active is True


def test_class_404(admin_client):
    assert admin_client.get("/turmas/9999").status_code == 404
