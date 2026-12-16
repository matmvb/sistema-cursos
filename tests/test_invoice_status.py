"""Regressão da precedência de situações das cobranças.

Regra oficial: paga → vencida → parcial → pendente. Uma cobrança com saldo em
aberto e vencimento anterior à data de referência é sempre Vencida, mesmo que
tenha recebido pagamentos parciais.
"""

from __future__ import annotations

from datetime import date, timedelta

from app.core.finance import (
    INVOICE_OVERDUE,
    INVOICE_PAID,
    INVOICE_PARTIAL,
    INVOICE_PENDING,
    competence_text,
    invoice_status,
    today_sao_paulo,
)
from app.database.session import get_session_factory
from app.models import Invoice, Payment, PaymentReversal, Receipt
from app.services import invoice_service
from tests.finance_helpers import generate_invoice, make_enrollment, pay, reverse

TODAY = today_sao_paulo()
DUE_DAY = 10


def _competence_offset(reference: date, months: int) -> str:
    index = reference.year * 12 + (reference.month - 1) + months
    year, month = divmod(index, 12)
    return competence_text(year, month + 1)


def make_invoices(admin_client, offsets: list[int]) -> list[int]:
    """Cria uma matrícula e uma cobrança por deslocamento de competência."""
    ctx = make_enrollment(
        admin_client, start_date="2025-01-10", due_day=str(DUE_DAY)
    )
    return [
        generate_invoice(
            admin_client, ctx["enrollment_id"], _competence_offset(TODAY, offset)
        )
        for offset in offsets
    ]


def make_invoice(admin_client, offset: int) -> int:
    return make_invoices(admin_client, [offset])[0]


def view(invoice_id: int, reference: date | None = None):
    with get_session_factory()() as session:
        invoice = invoice_service.get_invoice(session, invoice_id)
        return invoice_service.view_for_invoice(session, invoice, reference)


def invoice_row(invoice_id: int) -> Invoice:
    with get_session_factory()() as session:
        return session.get(Invoice, invoice_id)


def filtered_ids(session, status: str) -> set[int]:
    page = invoice_service.list_invoices(session, status=status, per_page=50)
    return {item.invoice.id for item in page.items}


def test_pending_and_partial_before_due(admin_client):
    invoice_id = make_invoice(admin_client, 1)
    pending = view(invoice_id)
    assert pending.status == INVOICE_PENDING
    assert pending.paid_cents == 0
    assert pending.balance_cents == 35000
    assert pending.invoice.due_date > TODAY

    assert pay(admin_client, invoice_id, "100,00", TODAY.isoformat()).status_code == 303
    partial = view(invoice_id)
    assert partial.status == INVOICE_PARTIAL
    assert partial.paid_cents == 10000
    assert partial.balance_cents == 25000
    assert partial.invoice.due_date > TODAY


def test_overdue_without_payment(admin_client):
    invoice_id = make_invoice(admin_client, -1)
    overdue = view(invoice_id)
    assert overdue.status == INVOICE_OVERDUE
    assert overdue.paid_cents == 0
    assert overdue.balance_cents == 35000
    assert overdue.invoice.due_date < TODAY

    with get_session_factory()() as session:
        assert invoice_id in filtered_ids(session, INVOICE_OVERDUE)
        assert invoice_id not in filtered_ids(session, INVOICE_PARTIAL)


def test_partial_payment_that_is_overdue_is_classified_overdue(admin_client):
    invoice_id = make_invoice(admin_client, -1)
    invoice = invoice_row(invoice_id)
    original_total = invoice.total_cents
    original_due = invoice.due_date

    assert pay(admin_client, invoice_id, "100,00", TODAY.isoformat()).status_code == 303
    overdue = view(invoice_id)
    assert overdue.status == INVOICE_OVERDUE
    assert overdue.paid_cents == 10000
    assert overdue.balance_cents == 25000
    assert overdue.invoice.total_cents == original_total
    assert overdue.invoice.due_date == original_due

    with get_session_factory()() as session:
        assert invoice_id in filtered_ids(session, INVOICE_OVERDUE)
        assert invoice_id not in filtered_ids(session, INVOICE_PARTIAL)
        totals = invoice_service.totals(session)
    assert totals["overdue_cents"] == 25000
    assert totals["overdue_count"] == 1
    assert totals["pending_cents"] == 0
    assert totals["pending_count"] == 0
    assert totals["received_cents"] == 10000


def test_full_payment_is_paid_before_and_after_due(admin_client):
    before_due, after_due = make_invoices(admin_client, [1, -1])

    assert pay(admin_client, before_due, "350,00", TODAY.isoformat()).status_code == 303
    assert pay(admin_client, after_due, "350,00", TODAY.isoformat()).status_code == 303

    before_view = view(before_due)
    after_view = view(after_due)
    for item in (before_view, after_view):
        assert item.status == INVOICE_PAID
        assert item.paid_cents == 35000
        assert item.balance_cents == 0


def test_partial_payment_followed_by_full_payment(admin_client):
    invoice_id = make_invoice(admin_client, 1)
    assert pay(admin_client, invoice_id, "100,00", TODAY.isoformat()).status_code == 303
    assert view(invoice_id).status == INVOICE_PARTIAL
    assert view(invoice_id).paid_cents == 10000
    assert view(invoice_id).balance_cents == 25000

    assert pay(admin_client, invoice_id, "250,00", TODAY.isoformat()).status_code == 303
    paid = view(invoice_id)
    assert paid.status == INVOICE_PAID
    assert paid.paid_cents == 35000
    assert paid.balance_cents == 0

    with get_session_factory()() as session:
        assert session.query(Payment).filter(Payment.invoice_id == invoice_id).count() == 2
        assert session.query(Receipt).filter(Receipt.invoice_id == invoice_id).count() == 2


def test_reversal_reopens_balance_and_preserves_history(admin_client):
    invoice_id = make_invoice(admin_client, -1)
    assert pay(admin_client, invoice_id, "350,00", TODAY.isoformat()).status_code == 303
    assert view(invoice_id).status == INVOICE_PAID

    with get_session_factory()() as session:
        payment_id = (
            session.query(Payment)
            .filter(Payment.invoice_id == invoice_id)
            .one()
            .id
        )
    assert reverse(admin_client, payment_id).status_code == 303

    reopened = view(invoice_id)
    assert reopened.status == INVOICE_OVERDUE
    assert reopened.paid_cents == 0
    assert reopened.balance_cents == 35000

    with get_session_factory()() as session:
        assert (
            session.query(Payment).filter(Payment.invoice_id == invoice_id).count()
            == 1
        )
        reversal = session.query(PaymentReversal).one()
        assert reversal.payment_id == payment_id
        assert reversal.amount_cents == 35000
        receipt = session.query(Receipt).filter(Receipt.payment_id == payment_id).one()
        assert receipt.cancelled_at is not None


def test_reference_date_boundary_for_due_date(admin_client):
    partial_id, no_payment_id = make_invoices(admin_client, [1, 2])
    assert pay(admin_client, partial_id, "100,00", TODAY.isoformat()).status_code == 303

    due = invoice_row(partial_id).due_date
    assert view(partial_id, due - timedelta(days=1)).status == INVOICE_PARTIAL
    assert view(partial_id, due).status == INVOICE_PARTIAL
    assert view(partial_id, due + timedelta(days=1)).status == INVOICE_OVERDUE

    # A mesma convenção vale para cobrança sem pagamento.
    no_payment_due = invoice_row(no_payment_id).due_date
    assert view(no_payment_id, no_payment_due - timedelta(days=1)).status == INVOICE_PENDING
    assert view(no_payment_id, no_payment_due).status == INVOICE_PENDING
    assert view(no_payment_id, no_payment_due + timedelta(days=1)).status == INVOICE_OVERDUE


def test_status_matrix_unit():
    due = date(2027, 1, 10)
    assert invoice_status(30000, 0, due, today=date(2027, 1, 9)) == INVOICE_PENDING
    assert invoice_status(30000, 10000, due, today=date(2027, 1, 9)) == INVOICE_PARTIAL
    assert invoice_status(30000, 0, due, today=due) == INVOICE_PENDING
    assert invoice_status(30000, 10000, due, today=due) == INVOICE_PARTIAL
    assert invoice_status(30000, 0, due, today=date(2027, 1, 11)) == INVOICE_OVERDUE
    assert invoice_status(30000, 10000, due, today=date(2027, 1, 11)) == INVOICE_OVERDUE
    assert invoice_status(30000, 30000, due, today=date(2027, 1, 9)) == INVOICE_PAID
    assert invoice_status(30000, 30000, due, today=date(2027, 1, 11)) == INVOICE_PAID


def test_totals_and_filters_match_central_classification(admin_client):
    pending_id, partial_id, overdue_id, paid_id = make_invoices(
        admin_client, [1, 2, -1, 3]
    )

    assert pay(admin_client, partial_id, "100,00", TODAY.isoformat()).status_code == 303
    assert pay(admin_client, overdue_id, "100,00", TODAY.isoformat()).status_code == 303
    assert pay(admin_client, paid_id, "350,00", TODAY.isoformat()).status_code == 303

    expected = {
        INVOICE_PENDING: {pending_id},
        INVOICE_PARTIAL: {partial_id},
        INVOICE_OVERDUE: {overdue_id},
        INVOICE_PAID: {paid_id},
    }
    with get_session_factory()() as session:
        for status, ids in expected.items():
            returned = filtered_ids(session, status)
            assert returned == ids
            assert all(
                item.status == status
                for item in invoice_service.list_invoices(
                    session, status=status, per_page=50
                ).items
            )

        totals = invoice_service.totals(session)

    assert totals["charged_cents"] == 140000
    assert totals["received_cents"] == 55000
    assert totals["pending_cents"] == 60000
    assert totals["overdue_cents"] == 25000
    assert totals["pending_count"] == 2
    assert totals["overdue_count"] == 1
    assert totals["open_count"] == 3
    assert totals["count"] == 4


def test_values_are_preserved_across_partial_and_overdue_transitions(admin_client):
    invoice_id = make_invoice(admin_client, -1)
    invoice = invoice_row(invoice_id)
    snapshot = (
        invoice.original_value_cents,
        invoice.discount_cents,
        invoice.total_cents,
        invoice.due_date,
    )

    assert pay(admin_client, invoice_id, "100,00", TODAY.isoformat()).status_code == 303
    partial = view(invoice_id)
    assert partial.status == INVOICE_OVERDUE
    assert partial.paid_cents == 10000
    assert partial.balance_cents == 25000

    with get_session_factory()() as session:
        current = session.get(Invoice, invoice_id)
        assert (
            current.original_value_cents,
            current.discount_cents,
            current.total_cents,
            current.due_date,
        ) == snapshot
        assert session.query(Payment).filter(Payment.invoice_id == invoice_id).count() == 1
