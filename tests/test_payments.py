"""Testes de pagamentos, saldos, situações e concorrência."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from app.core.finance import competence_text, invoice_status, previous_months, today_sao_paulo
from app.database.session import get_session_factory
from app.models import Invoice, Payment, Receipt
from app.schemas.finance import PaymentForm
from app.services import payment_service
from app.services.errors import DomainError
from tests.finance_helpers import generate_invoice, invoice_view, make_enrollment, pay

TODAY = today_sao_paulo()


def make_invoice(admin_client, **overrides) -> int:
    ctx = make_enrollment(admin_client, start_date="2026-01-10", **overrides)
    return generate_invoice(admin_client, ctx["enrollment_id"], "2027-01")


def test_full_payment_marks_invoice_paid(admin_client):
    invoice_id = make_invoice(admin_client)
    response = pay(admin_client, invoice_id, "350,00", TODAY.isoformat(), "pix")
    assert response.status_code == 303

    view = invoice_view(invoice_id)
    assert view.paid_cents == 35000
    assert view.balance_cents == 0
    assert view.status == "paid"
    with get_session_factory()() as session:
        assert session.query(Payment).count() == 1
        assert session.query(Receipt).count() == 1


def test_partial_payment_and_multiple_payments(admin_client):
    invoice_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", TODAY.isoformat(), "pix").status_code == 303
    view = invoice_view(invoice_id)
    assert view.paid_cents == 10000
    assert view.balance_cents == 25000
    assert view.status == "partial"

    assert pay(admin_client, invoice_id, "150,00", TODAY.isoformat(), "cash").status_code == 303
    view = invoice_view(invoice_id)
    assert view.paid_cents == 25000
    assert view.balance_cents == 10000
    assert view.status == "partial"

    assert pay(admin_client, invoice_id, "100,00", TODAY.isoformat(), "transfer").status_code == 303
    view = invoice_view(invoice_id)
    assert view.paid_cents == 35000
    assert view.status == "paid"


def test_zero_negative_and_overpayment_are_blocked(admin_client):
    invoice_id = make_invoice(admin_client)
    zero = pay(admin_client, invoice_id, "0,00", TODAY.isoformat())
    assert zero.status_code == 400
    assert "maior que zero" in zero.text

    negative = pay(admin_client, invoice_id, "-1,00", TODAY.isoformat())
    assert negative.status_code == 400
    assert "negativo" in negative.text

    over = pay(admin_client, invoice_id, "350,01", TODAY.isoformat())
    assert over.status_code == 400
    assert "supera o saldo" in over.text
    with get_session_factory()() as session:
        assert session.query(Payment).count() == 0


def test_payment_date_in_future_is_blocked(admin_client):
    invoice_id = make_invoice(admin_client)
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    response = pay(admin_client, invoice_id, "100,00", tomorrow)
    assert response.status_code == 400
    assert "não pode estar no futuro" in response.text


def test_payment_status_overdue_and_partial_precedence():
    today = date(2027, 1, 10)
    assert invoice_status(10000, 0, date(2027, 1, 9), today) == "overdue"
    assert invoice_status(10000, 0, date(2027, 1, 10), today) == "pending"
    assert invoice_status(10000, 5000, date(2027, 1, 9), today) == "overdue"
    assert invoice_status(10000, 5000, date(2027, 1, 11), today) == "partial"
    assert invoice_status(10000, 10000, date(2027, 1, 1), today) == "paid"


def test_generated_invoice_becomes_overdue(admin_client):
    today = today_sao_paulo()
    previous = previous_months(today, 2)[0]
    competence = competence_text(*previous)
    ctx = make_enrollment(admin_client, start_date="2025-01-10", due_day="10")
    invoice_id = generate_invoice(admin_client, ctx["enrollment_id"], competence)
    view = invoice_view(invoice_id)
    assert view.status == "overdue"
    assert view.balance_cents == 35000


def test_payment_concurrency_prevents_overpayment(admin_client):
    invoice_id = make_invoice(admin_client)
    payload = {
        "amount_cents": "350,00",
        "payment_date": TODAY.isoformat(),
        "method": "pix",
        "notes": "",
    }

    def attempt():
        form = PaymentForm.model_validate(payload)
        with get_session_factory()() as session:
            try:
                payment_service.register_payment(session, invoice_id, form, "127.0.0.1")
                return "ok"
            except DomainError as exc:
                return exc.message

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))

    assert results.count("ok") == 1
    assert any("quitada" in item.lower() or "supera" in item.lower() for item in results)
    with get_session_factory()() as session:
        assert session.query(Payment).filter(Payment.invoice_id == invoice_id).count() == 1
        invoice = session.get(Invoice, invoice_id)
        assert invoice.total_cents == 35000
