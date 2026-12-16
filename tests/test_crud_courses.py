"""Testes de CRUD, valores em centavos e exclusão lógica de cursos."""

from __future__ import annotations

from app.database.session import get_session_factory
from app.models import AuditLog, Course
from tests.registry_helpers import (
    create_class,
    create_course,
    created_id,
    csrf,
    post_action,
)


def test_create_course_stores_money_in_cents(admin_client):
    course_id = created_id(create_course(admin_client))
    with get_session_factory()() as session:
        course = session.get(Course, course_id)
        assert course.name == "Informática Básica"
        assert course.default_price_cents == 35000
        assert isinstance(course.default_price_cents, int)
        assert course.workload_hours == 40
        assert course.duration_months == 6
        assert course.active is True
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "course.create" in actions

    detail = admin_client.get(f"/cursos/{course_id}")
    assert detail.status_code == 200
    assert "R$ 350,00" in detail.text


def test_course_money_parsing_with_thousands(admin_client):
    response = create_course(admin_client, default_price_cents="R$ 1.234,56")
    course_id = created_id(response)
    with get_session_factory()() as session:
        assert session.get(Course, course_id).default_price_cents == 123456


def test_course_rejects_invalid_money(admin_client):
    response = create_course(admin_client, default_price_cents="-10,00")
    assert response.status_code == 400
    assert "negativo" in response.text


def test_course_name_is_unique_case_insensitive(admin_client):
    assert create_course(admin_client).status_code == 303
    duplicate = create_course(admin_client, name="informática básica")
    assert duplicate.status_code == 400
    assert "Já existe um curso" in duplicate.text
    with get_session_factory()() as session:
        assert session.query(Course).count() == 1


def test_course_edit_and_search(admin_client):
    course_id = created_id(create_course(admin_client))
    created_id(create_course(admin_client, name="Excel Avançado"))

    response = admin_client.post(
        f"/cursos/{course_id}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "name": "Informática Completa",
            "description": "Conteúdo atualizado",
            "workload_hours": "80",
            "duration_months": "12",
            "default_price_cents": "400,00",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    with get_session_factory()() as session:
        course = session.get(Course, course_id)
        assert course.name == "Informática Completa"
        assert course.default_price_cents == 40000

    listing = admin_client.get("/cursos?q=Excel")
    assert "Excel Avançado" in listing.text
    assert "Informática Completa" not in listing.text


def test_course_with_class_cannot_be_deactivated(admin_client):
    course_id = created_id(create_course(admin_client))
    created_id(create_class(admin_client, course_id))

    response = admin_client.post(
        f"/cursos/{course_id}/inativar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=True,
    )
    assert "1 turma" in response.text
    with get_session_factory()() as session:
        assert session.get(Course, course_id).active is True


def test_course_deactivate_reactivate(admin_client):
    course_id = created_id(create_course(admin_client))
    assert post_action(admin_client, f"/cursos/{course_id}/inativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(Course, course_id).active is False
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "course.deactivate" in actions

    assert post_action(admin_client, f"/cursos/{course_id}/reativar").status_code == 303
    assert admin_client.get(f"/cursos/{course_id}").status_code == 200


def test_course_can_be_deactivated_after_classes_are_inactive(admin_client):
    course_id = created_id(create_course(admin_client))
    class_id = created_id(create_class(admin_client, course_id))

    assert post_action(admin_client, f"/turmas/{class_id}/inativar").status_code == 303
    assert post_action(admin_client, f"/cursos/{course_id}/inativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(Course, course_id).active is False


def test_course_404(admin_client):
    assert admin_client.get("/cursos/9999").status_code == 404
