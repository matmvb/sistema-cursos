"""Testes de valores, descontos e validações da matrícula."""

from __future__ import annotations

from app.database.session import get_session_factory
from app.models import AuditLog, Course, Enrollment, EnrollmentHistory
from tests.registry_helpers import (
    create_class,
    create_course,
    create_enrollment,
    created_id,
    enrollment_context,
    post_action,
)


def test_valid_enrollment_stores_cents_and_history(admin_client):
    ctx = enrollment_context(admin_client)
    response = create_enrollment(
        admin_client,
        ctx["student_id"],
        ctx["course_id"],
        ctx["class_id"],
        contracted_value_cents="350,00",
        discount_type="fixed",
        discount_value="50,00",
    )
    enrollment_id = created_id(response)

    with get_session_factory()() as session:
        enrollment = session.get(Enrollment, enrollment_id)
        assert enrollment.contracted_value_cents == 35000
        assert enrollment.discount_cents == 5000
        assert enrollment.final_value_cents == 30000
        assert enrollment.discount_type == "fixed"
        assert enrollment.discount_percent_bp is None
        assert enrollment.due_day == 10
        assert enrollment.status == "active"
        assert enrollment.student_id == ctx["student_id"]
        assert enrollment.course_id == ctx["course_id"]
        assert enrollment.class_id == ctx["class_id"]

        history = (
            session.query(EnrollmentHistory)
            .filter(EnrollmentHistory.enrollment_id == enrollment_id)
            .all()
        )
        assert len(history) == 1
        assert history[0].source == "create"
        assert "Valor final" in history[0].changes
        actions = [row.action for row in session.query(AuditLog).all()]

    assert "enrollment.create" in actions
    detail = admin_client.get(f"/matriculas/{enrollment_id}")
    assert detail.status_code == 200
    assert "R$ 350,00" in detail.text
    assert "R$ 50,00" in detail.text
    assert "R$ 300,00" in detail.text


def test_percent_discount_calculation(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client,
            ctx["student_id"],
            ctx["course_id"],
            ctx["class_id"],
            contracted_value_cents="350,00",
            discount_type="percent",
            discount_value="10,5",
        )
    )
    with get_session_factory()() as session:
        enrollment = session.get(Enrollment, enrollment_id)
        assert enrollment.discount_percent_bp == 1050
        assert enrollment.discount_cents == 3675
        assert enrollment.final_value_cents == 31325


def test_fixed_discount_cannot_exceed_contracted(admin_client):
    ctx = enrollment_context(admin_client)
    response = create_enrollment(
        admin_client,
        ctx["student_id"],
        ctx["course_id"],
        ctx["class_id"],
        contracted_value_cents="350,00",
        discount_type="fixed",
        discount_value="400,00",
    )
    assert response.status_code == 400
    assert "superior ao valor contratado" in response.text
    with get_session_factory()() as session:
        assert session.query(Enrollment).count() == 0


def test_percent_cannot_exceed_100(admin_client):
    ctx = enrollment_context(admin_client)
    response = create_enrollment(
        admin_client,
        ctx["student_id"],
        ctx["course_id"],
        ctx["class_id"],
        discount_type="percent",
        discount_value="101",
    )
    assert response.status_code == 400
    assert "superior a 100" in response.text


def test_negative_values_and_invalid_due_day(admin_client):
    ctx = enrollment_context(admin_client)
    negative = create_enrollment(
        admin_client,
        ctx["student_id"],
        ctx["course_id"],
        ctx["class_id"],
        contracted_value_cents="-1,00",
    )
    assert negative.status_code == 400
    assert "negativo" in negative.text

    invalid_due = create_enrollment(
        admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"], due_day="32"
    )
    assert invalid_due.status_code == 400
    assert "menor ou igual a 31" in invalid_due.text


def test_missing_contracted_value_is_rejected(admin_client):
    ctx = enrollment_context(admin_client)
    response = create_enrollment(
        admin_client,
        ctx["student_id"],
        ctx["course_id"],
        ctx["class_id"],
        contracted_value_cents="",
    )
    assert response.status_code == 400
    assert "Informe o valor contratado" in response.text


def test_missing_student_or_class(admin_client):
    ctx = enrollment_context(admin_client)
    missing_student = create_enrollment(
        admin_client, 9999, ctx["course_id"], ctx["class_id"]
    )
    assert missing_student.status_code == 400
    assert "aluno selecionado não existe" in missing_student.text.lower()

    missing_class = create_enrollment(
        admin_client, ctx["student_id"], ctx["course_id"], 9999
    )
    assert missing_class.status_code == 400
    assert "turma selecionada não existe" in missing_class.text.lower()


def test_course_and_class_must_match(admin_client):
    ctx = enrollment_context(admin_client)
    other_course = created_id(create_course(admin_client, name="Outro Curso"))
    other_class = created_id(create_class(admin_client, other_course))

    response = create_enrollment(
        admin_client, ctx["student_id"], ctx["course_id"], other_class
    )
    assert response.status_code == 400
    assert "não pertence ao curso informado" in response.text


def test_inactive_student_class_and_course_are_blocked(admin_client):
    ctx = enrollment_context(admin_client)
    assert post_action(admin_client, f"/alunos/{ctx['student_id']}/inativar").status_code == 303
    inactive_student = create_enrollment(
        admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
    )
    assert inactive_student.status_code == 400
    assert "aluno selecionado está inativo" in inactive_student.text.lower()

    # Reativa o aluno e inativa a turma.
    assert post_action(admin_client, f"/alunos/{ctx['student_id']}/reativar").status_code == 303
    assert post_action(admin_client, f"/turmas/{ctx['class_id']}/inativar").status_code == 303
    inactive_class = create_enrollment(
        admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
    )
    assert inactive_class.status_code == 400
    assert "turma selecionada está inativa" in inactive_class.text.lower()

    # Inativa diretamente o curso para simular estado inconsistente no banco.
    with get_session_factory()() as session:
        course = session.get(Course, ctx["course_id"])
        course.active = False
        session.commit()
    inactive_course = create_enrollment(
        admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
    )
    assert inactive_course.status_code == 400
    assert "curso selecionado está inativo" in inactive_course.text.lower()


def test_invalid_discount_type_is_rejected(admin_client):
    ctx = enrollment_context(admin_client)
    response = create_enrollment(
        admin_client,
        ctx["student_id"],
        ctx["course_id"],
        ctx["class_id"],
        discount_type="outro",
    )
    assert response.status_code == 400
    assert "Tipo de desconto inválido" in response.text
