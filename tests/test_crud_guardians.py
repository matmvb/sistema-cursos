"""Testes de CRUD, busca, exclusão lógica e vínculos de responsáveis."""

from __future__ import annotations

from app.database.session import get_session_factory
from app.models import AuditLog, Guardian, StudentGuardian
from tests.registry_helpers import (
    create_guardian,
    create_student,
    created_id,
    csrf,
    post_action,
)
from tests.test_validators import make_cpf


def guardian_cpf(seed: int) -> str:
    return make_cpf(f"{seed:09d}")


def test_create_guardian_normalizes_and_audits(admin_client):
    response = create_guardian(admin_client)
    guardian_id = created_id(response)

    with get_session_factory()() as session:
        guardian = session.get(Guardian, guardian_id)
        assert guardian is not None
        assert guardian.name == "Maria da Silva"
        assert guardian.cpf == "52998224725"
        assert guardian.phone_primary == "11988887777"
        assert guardian.state == "SP"
        assert guardian.active is True
        actions = [row.action for row in session.query(AuditLog).all()]

    assert "guardian.create" in actions
    detail = admin_client.get(f"/responsaveis/{guardian_id}")
    assert detail.status_code == 200
    assert "Maria da Silva" in detail.text
    assert "529.982.247-25" in detail.text
    assert "(11) 98888-7777" in detail.text


def test_guardian_rejects_invalid_cpf(admin_client):
    response = create_guardian(admin_client, cpf="123.456.789-00")
    assert response.status_code == 400
    assert "CPF inválido" in response.text
    with get_session_factory()() as session:
        assert session.query(Guardian).count() == 0


def test_guardian_requires_name_and_primary_phone(admin_client):
    missing_name = create_guardian(admin_client, name=" ")
    assert missing_name.status_code == 400
    assert "pelo menos 3 caracteres" in missing_name.text

    missing_phone = create_guardian(admin_client, phone_primary="")
    assert missing_phone.status_code == 400
    assert "Informe o telefone principal" in missing_phone.text


def test_guardian_duplicate_cpf_is_blocked(admin_client):
    assert create_guardian(admin_client).status_code == 303
    duplicate = create_guardian(admin_client, name="Outro Nome")
    assert duplicate.status_code == 400
    assert "Já existe um responsável" in duplicate.text
    with get_session_factory()() as session:
        assert session.query(Guardian).count() == 1


def test_guardian_edit_updates_and_audits(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    response = admin_client.post(
        f"/responsaveis/{guardian_id}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "name": "Maria da Silva Atualizada",
            "cpf": "529.982.247-25",
            "phone_primary": "(11) 90000-1111",
            "city": "Campinas",
            "state": "SP",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    with get_session_factory()() as session:
        guardian = session.get(Guardian, guardian_id)
        assert guardian.name == "Maria da Silva Atualizada"
        assert guardian.phone_primary == "11900001111"
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "guardian.update" in actions


def test_guardian_search_and_status_filter(admin_client):
    created_id(create_guardian(admin_client, name="Maria da Silva"))
    created_id(
        create_guardian(
            admin_client,
            name="Carlos Pereira",
            cpf=guardian_cpf(1001),
            phone_primary="(21) 98888-0000",
        )
    )

    by_name = admin_client.get("/responsaveis?q=Carlos")
    assert "Carlos Pereira" in by_name.text
    assert "Maria da Silva" not in by_name.text

    by_cpf = admin_client.get("/responsaveis?q=529.982.247-25")
    assert "Maria da Silva" in by_cpf.text
    assert "Carlos Pereira" not in by_cpf.text

    admin_client.post(
        "/responsaveis/2/inativar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=False,
    )
    inactive = admin_client.get("/responsaveis?status=inactive")
    assert "Carlos Pereira" in inactive.text
    assert "Maria da Silva" not in inactive.text


def test_guardian_pagination(admin_client):
    for index in range(1, 17):
        response = create_guardian(
            admin_client,
            name=f"Responsável {index:02d}",
            cpf=guardian_cpf(2000 + index),
            phone_primary=f"(11) 9000{index:04d}",
        )
        assert response.status_code == 303

    first = admin_client.get("/responsaveis")
    assert "Exibindo 1–15 de 16" in first.text
    second = admin_client.get("/responsaveis?page=2")
    assert "Exibindo 16–16 de 16" in second.text


def test_guardian_logical_delete_and_reactivate(admin_client):
    guardian_id = created_id(create_guardian(admin_client))

    response = post_action(admin_client, f"/responsaveis/{guardian_id}/inativar")
    assert response.status_code == 303
    with get_session_factory()() as session:
        guardian = session.get(Guardian, guardian_id)
        assert guardian.active is False
        assert guardian.name == "Maria da Silva"
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "guardian.deactivate" in actions

    response = post_action(admin_client, f"/responsaveis/{guardian_id}/reativar")
    assert response.status_code == 303
    with get_session_factory()() as session:
        assert session.get(Guardian, guardian_id).active is True


def test_guardian_with_student_cannot_be_deactivated(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    student_id = created_id(create_student(admin_client, [guardian_id]))

    response = admin_client.post(
        f"/responsaveis/{guardian_id}/inativar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=True,
    )
    assert "vinculado a 1 aluno" in response.text
    with get_session_factory()() as session:
        assert session.get(Guardian, guardian_id).active is True
        assert session.query(StudentGuardian).count() == 1
    assert admin_client.get(f"/alunos/{student_id}").status_code == 200


def test_guardian_can_be_deactivated_when_students_are_inactive(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    student_id = created_id(create_student(admin_client, [guardian_id]))

    assert post_action(admin_client, f"/alunos/{student_id}/inativar").status_code == 303
    assert post_action(admin_client, f"/responsaveis/{guardian_id}/inativar").status_code == 303
    with get_session_factory()() as session:
        assert session.get(Guardian, guardian_id).active is False


def test_guardian_detail_404(admin_client):
    assert admin_client.get("/responsaveis/9999").status_code == 404
