"""Testes de CRUD, vínculos e responsável financeiro de alunos."""

from __future__ import annotations

from app.database.session import get_session_factory
from app.models import AuditLog, Guardian, Student, StudentGuardian
from tests.registry_helpers import (
    create_guardian,
    create_student,
    created_id,
    csrf,
    post_action,
)
from tests.test_validators import make_cpf


def second_guardian(client, *, name="Carlos Pereira", cpf_seed=3001):
    return created_id(
        create_guardian(
            client,
            name=name,
            cpf=make_cpf(f"{cpf_seed:09d}"),
            phone_primary="(21) 97777-0000",
            email="carlos@example.com",
        )
    )


def test_student_with_multiple_guardians_and_financial(admin_client):
    first = created_id(create_guardian(admin_client))
    second = second_guardian(admin_client)
    student_id = created_id(
        create_student(admin_client, [first, second], financial_id=second)
    )

    with get_session_factory()() as session:
        student = session.get(Student, student_id)
        links = (
            session.query(StudentGuardian)
            .filter(StudentGuardian.student_id == student_id)
            .all()
        )
        assert len(links) == 2
        financial = [link for link in links if link.is_financial]
        assert len(financial) == 1
        assert financial[0].guardian_id == second
        assert student.cpf is None
        actions = [row.action for row in session.query(AuditLog).all()]

    assert "student.create" in actions
    detail = admin_client.get(f"/alunos/{student_id}")
    assert detail.status_code == 200
    assert "Maria da Silva" in detail.text
    assert "Carlos Pereira" in detail.text
    assert "Responsável financeiro" in detail.text


def test_same_guardian_can_have_multiple_students(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    first = created_id(create_student(admin_client, [guardian_id], name="Aluno Um"))
    second = created_id(create_student(admin_client, [guardian_id], name="Aluno Dois"))

    with get_session_factory()() as session:
        assert (
            session.query(StudentGuardian)
            .filter(StudentGuardian.guardian_id == guardian_id)
            .count()
            == 2
        )
        assert session.query(Student).count() == 2

    listing = admin_client.get("/alunos?q=Maria")
    assert "Aluno Um" in listing.text
    assert "Aluno Dois" in listing.text
    assert admin_client.get(f"/alunos/{first}").status_code == 200
    assert admin_client.get(f"/alunos/{second}").status_code == 200


def test_student_requires_at_least_one_guardian(admin_client):
    response = create_student(admin_client, [], financial_id=1)
    assert response.status_code == 400
    assert "pelo menos um responsável" in response.text
    with get_session_factory()() as session:
        assert session.query(Student).count() == 0


def test_financial_guardian_must_be_linked(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    response = create_student(admin_client, [guardian_id], financial_id=9999)
    assert response.status_code == 400
    assert "deve estar entre os responsáveis" in response.text


def test_student_requires_birth_date(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    response = create_student(admin_client, [guardian_id], birth_date="")
    assert response.status_code == 400
    assert "data de nascimento" in response.text.lower()


def test_student_invalid_cpf(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    response = create_student(admin_client, [guardian_id], cpf="111.111.111-11")
    assert response.status_code == 400
    assert "CPF inválido" in response.text


def test_student_edit_can_change_financial_and_links(admin_client):
    first = created_id(create_guardian(admin_client))
    second = second_guardian(admin_client)
    student_id = created_id(create_student(admin_client, [first, second], financial_id=first))

    response = admin_client.post(
        f"/alunos/{student_id}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "name": "Ana Aluna Editada",
            "birth_date": "2012-08-20",
            "phone": "(11) 95555-4444",
            "email": "ana@example.com",
            "guardian_ids": [str(second)],
            "financial_guardian_id": str(second),
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    with get_session_factory()() as session:
        links = (
            session.query(StudentGuardian)
            .filter(StudentGuardian.student_id == student_id)
            .all()
        )
        assert len(links) == 1
        assert links[0].guardian_id == second
        assert links[0].is_financial is True
        assert session.get(Student, student_id).name == "Ana Aluna Editada"
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "student.update" in actions

    # Sem vínculo, o primeiro responsável pode ser inativado.
    with get_session_factory()() as session:
        guardian = session.get(Guardian, first)
        assert guardian.active is True
    response = post_action(admin_client, f"/responsaveis/{first}/inativar")
    assert response.status_code == 303


def test_student_deactivate_and_reactivate(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    student_id = created_id(create_student(admin_client, [guardian_id]))

    assert post_action(admin_client, f"/alunos/{student_id}/inativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(Student, student_id).active is False
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "student.deactivate" in actions

    assert post_action(admin_client, f"/alunos/{student_id}/reativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(Student, student_id).active is True


def test_student_404(admin_client):
    assert admin_client.get("/alunos/9999").status_code == 404
