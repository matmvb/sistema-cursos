"""Segurança, auditoria, persistência, dashboard e migração do financeiro."""

from __future__ import annotations

import sqlite3

from app.core.finance import today_sao_paulo
from app.database.session import get_session_factory
from app.models import AuditLog, Payment, Receipt
from tests.finance_helpers import (
    generate_invoice,
    invoice_view,
    make_enrollment,
    pay,
    reverse,
)
from tests.registry_helpers import csrf


def make_invoice(admin_client) -> int:
    ctx = make_enrollment(admin_client, start_date="2026-01-10")
    return generate_invoice(admin_client, ctx["enrollment_id"], "2027-01")


def test_finance_posts_require_csrf(admin_client):
    invoice_id = make_invoice(admin_client)
    no_csrf = admin_client.post(
        "/financeiro/gerar",
        data={"competence": "2027-01", "enrollment_ids": ["1"]},
        follow_redirects=False,
    )
    assert no_csrf.status_code == 400

    payment = admin_client.post(
        f"/financeiro/cobrancas/{invoice_id}/pagamentos",
        data={
            "amount_cents": "100,00",
            "payment_date": today_sao_paulo().isoformat(),
            "method": "pix",
        },
        follow_redirects=False,
    )
    assert payment.status_code == 400

    with get_session_factory()() as session:
        assert session.query(Payment).count() == 0


def test_finance_audit_trail(admin_client):
    invoice_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        payment_id = session.query(Payment).one().id
    assert reverse(admin_client, payment_id).status_code == 303
    with get_session_factory()() as session:
        receipt_id = session.query(Receipt).one().id
    assert admin_client.post(
        f"/financeiro/recibos/{receipt_id}/cancelar",
        data={"csrf_token": csrf(admin_client), "reason": "Cancelamento"},
        follow_redirects=False,
    ).status_code == 303

    with get_session_factory()() as session:
        actions = {row.action for row in session.query(AuditLog).all()}
    assert {
        "invoice.generate",
        "payment.create",
        "payment.reverse",
        "receipt.issue",
        "receipt.cancel",
    } <= actions


def test_dashboard_shows_real_financial_data(admin_client):
    invoice_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303

    response = admin_client.get("/")
    assert response.status_code == 200
    assert "Dados de demonstração" not in response.text
    assert "Recebido no mês" in response.text
    assert "R$ 100,00" in response.text
    assert "Aluno 1" in response.text
    assert "Recibo 1" in response.text


def test_finance_list_filters(admin_client):
    invoice_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "350,00", today_sao_paulo().isoformat()).status_code == 303

    paid = admin_client.get("/financeiro?status=paid")
    assert "Aluno 1" in paid.text
    assert "Paga" in paid.text

    pending = admin_client.get("/financeiro?status=pending")
    assert "Nenhuma cobrança encontrada" in pending.text

    by_competence = admin_client.get("/financeiro?competence=2027-01")
    assert "Aluno 1" in by_competence.text
    assert "01/2027" in by_competence.text


def test_no_physical_delete_routes(admin_client):
    invoice_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        payment_id = session.query(Payment).one().id
        receipt_id = session.query(Receipt).one().id
    assert admin_client.request("DELETE", f"/financeiro/cobrancas/{invoice_id}").status_code == 405
    assert admin_client.request("DELETE", f"/financeiro/pagamentos/{payment_id}").status_code in (404, 405)
    assert admin_client.request("DELETE", f"/financeiro/recibos/{receipt_id}").status_code == 405


def test_financial_data_persists_after_restart(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.database.session import reset_engine
    from app.main import create_app

    monkeypatch.setenv("SC_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    reset_engine()

    first_app = create_app()
    try:
        with TestClient(first_app) as first_client:
            invoice_id = make_invoice(first_client)
            assert pay(first_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    finally:
        reset_engine()
        get_settings.cache_clear()

    second_app = create_app()
    try:
        with TestClient(second_app) as second_client:
            view = invoice_view(invoice_id)
            assert view.paid_cents == 10000
            page = second_client.get(f"/financeiro/cobrancas/{invoice_id}")
            assert page.status_code == 200
            assert "R$ 100,00" in page.text
    finally:
        reset_engine()
        get_settings.cache_clear()


def test_migration_0004_preserves_enrollment_data(tmp_path, monkeypatch):
    from alembic import command

    from app.core.config import get_settings
    from app.database.session import alembic_config, reset_engine, run_migrations

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    monkeypatch.setenv("SC_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_engine()

    try:
        command.upgrade(alembic_config(), "0003_enrollments")
        db_path = data_dir / "sistema.db"
        connection = sqlite3.connect(db_path)
        connection.execute(
            "INSERT INTO guardians (name, phone_primary) VALUES ('Responsável Legado', '11999998888')"
        )
        connection.execute(
            "INSERT INTO students (name, birth_date) VALUES ('Aluno Legado', '2010-01-01')"
        )
        connection.execute("INSERT INTO courses (name) VALUES ('Curso Legado')")
        connection.execute(
            "INSERT INTO classes (name, course_id, weekdays, start_time, end_time, capacity) "
            "VALUES ('Turma Legada', 1, 1, '18:00:00', '20:00:00', 20)"
        )
        connection.execute(
            "INSERT INTO enrollments (student_id, course_id, class_id, enrollment_date, "
            "start_date, contracted_value_cents, discount_type, discount_cents, "
            "final_value_cents, due_day, status) "
            "VALUES (1, 1, 1, '2026-01-10', '2026-01-10', 35000, 'fixed', 0, 35000, 10, 'active')"
        )
        connection.commit()
        connection.close()

        run_migrations()

        connection = sqlite3.connect(db_path)
        try:
            counts = {
                table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("guardians", "students", "courses", "classes", "enrollments")
            }
            revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
            sequences = connection.execute(
                "SELECT last_number FROM receipt_sequence WHERE id = 1"
            ).fetchone()
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
        finally:
            connection.close()

        assert counts == {
            "guardians": 1,
            "students": 1,
            "courses": 1,
            "classes": 1,
            "enrollments": 1,
        }
        assert revision == ("0005_attendance",)
        assert sequences == (0,)
        assert {"invoices", "payments", "payment_reversals", "receipts"} <= tables
        assert integrity == ("ok",)
    finally:
        reset_engine()
        get_settings.cache_clear()
