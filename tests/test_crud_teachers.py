"""Testes de CRUD e exclusão lógica de professores."""

from __future__ import annotations

from app.database.session import get_session_factory
from app.models import AuditLog, Teacher
from tests.registry_helpers import (
    create_class,
    create_course,
    create_teacher,
    created_id,
    csrf,
    post_action,
)


def test_create_teacher_and_detail(admin_client):
    teacher_id = created_id(create_teacher(admin_client))
    with get_session_factory()() as session:
        teacher = session.get(Teacher, teacher_id)
        assert teacher.name == "João Professor"
        assert teacher.phone == "11977776666"
        assert teacher.email == "joao.professor@example.com"
        assert teacher.active is True
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "teacher.create" in actions
    detail = admin_client.get(f"/professores/{teacher_id}")
    assert detail.status_code == 200
    assert "João Professor" in detail.text


def test_teacher_edit_and_search(admin_client):
    first = created_id(create_teacher(admin_client))
    second = created_id(create_teacher(admin_client, name="Carla Professora", phone=""))

    response = admin_client.post(
        f"/professores/{first}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "name": "João Professor Editado",
            "phone": "(11) 91111-2222",
            "email": "joao.novo@example.com",
            "notes": "Observação",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    with get_session_factory()() as session:
        teacher = session.get(Teacher, first)
        assert teacher.name == "João Professor Editado"
        assert teacher.phone == "11911112222"

    listing = admin_client.get("/professores?q=Carla")
    assert "Carla Professora" in listing.text
    assert "João Professor Editado" not in listing.text
    assert f"/professores/{second}" in listing.text


def test_teacher_invalid_phone(admin_client):
    response = create_teacher(admin_client, phone="1234")
    assert response.status_code == 400
    assert "Telefone inválido" in response.text


def test_teacher_deactivate_reactivate(admin_client):
    teacher_id = created_id(create_teacher(admin_client))
    assert post_action(admin_client, f"/professores/{teacher_id}/inativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(Teacher, teacher_id).active is False
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "teacher.deactivate" in actions

    assert post_action(admin_client, f"/professores/{teacher_id}/reativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(Teacher, teacher_id).active is True


def test_teacher_with_class_cannot_be_deactivated(admin_client):
    teacher_id = created_id(create_teacher(admin_client))
    course_id = created_id(create_course(admin_client))
    class_id = created_id(create_class(admin_client, course_id, teacher_id))

    response = admin_client.post(
        f"/professores/{teacher_id}/inativar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=True,
    )
    assert "vinculado a 1 turma" in response.text
    with get_session_factory()() as session:
        assert session.get(Teacher, teacher_id).active is True
    assert admin_client.get(f"/turmas/{class_id}").status_code == 200


def test_teacher_404(admin_client):
    assert admin_client.get("/professores/9999").status_code == 404


def test_teacher_can_be_deactivated_after_classes_are_inactive(admin_client):
    teacher_id = created_id(create_teacher(admin_client))
    course_id = created_id(create_course(admin_client))
    class_id = created_id(create_class(admin_client, course_id, teacher_id))

    assert post_action(admin_client, f"/turmas/{class_id}/inativar").status_code == 303
    assert post_action(admin_client, f"/professores/{teacher_id}/inativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(Teacher, teacher_id).active is False
