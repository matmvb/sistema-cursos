"""Rotas do módulo financeiro."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.finance import (
    INVOICE_STATUS_LABELS,
    INVOICE_STATUSES,
    PAYMENT_METHODS,
    competence_label,
    today_sao_paulo,
)
from app.database.session import get_db
from app.models import Invoice, Payment
from app.schemas.common import format_cents_for_input
from app.schemas.finance import (
    GenerationForm,
    InstitutionForm,
    PaymentForm,
    ReceiptCancelForm,
    ReversalForm,
)
from app.services import (
    course_service,
    institution_service,
    invoice_service,
    payment_service,
    receipt_service,
)
from app.services.errors import DomainError
from app.web import client_ip, csrf_error, csrf_is_valid, flash, redirect, render
from app.web_forms import (
    form_errors,
    generation_payload,
    institution_payload,
    institution_values,
    payment_defaults,
    payment_payload,
    receipt_cancel_payload,
    reversal_payload,
)

router = APIRouter()


def _current_competence() -> str:
    today = today_sao_paulo()
    return f"{today.year:04d}-{today.month:02d}"


def _competence_options(db: Session) -> list[str]:
    return list(
        db.scalars(
            select(Invoice.competence)
            .distinct()
            .order_by(Invoice.competence.desc())
        )
    )


@router.get("/financeiro")
def finance_list(
    request: Request,
    q: str = "",
    competence: str = "",
    status: str = "all",
    course_id: int | None = None,
    page: int = 1,
    db: Session = Depends(get_db),
):
    try:
        result = invoice_service.list_invoices(
            db,
            q=q,
            competence=competence,
            status=status,
            course_id=course_id,
            page=page,
        )
        totals = invoice_service.totals(
            db, competence=competence, course_id=course_id, q=q
        )
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect("/financeiro")

    return render(
        request,
        "finance/list.html",
        page_obj=result,
        totals=totals,
        q=q,
        competence=competence,
        status=status,
        selected_course_id=course_id,
        competences=_competence_options(db),
        courses=course_service.course_choices(db),
        status_options=INVOICE_STATUS_LABELS,
        status_values=INVOICE_STATUSES,
        current_competence=_current_competence(),
    )


def _render_generation(
    request: Request,
    db: Session,
    *,
    form: dict[str, Any],
    errors: dict[str, str] | None = None,
    preview: invoice_service.GenerationPreview | None = None,
    status_code: int = 200,
):
    enrollments = invoice_service.generation_enrollments(db)
    selected: set[int] = set()
    for value in form.get("enrollment_ids", []) or []:
        try:
            selected.add(int(value))
        except (TypeError, ValueError):
            continue
    return render(
        request,
        "finance/generate.html",
        form=form,
        errors=errors or {},
        preview=preview,
        enrollments=enrollments,
        selected_ids=selected,
        current_competence=_current_competence(),
        status_code=status_code,
    )


@router.get("/financeiro/gerar")
def generation_page(request: Request, db: Session = Depends(get_db)):
    enrollments = invoice_service.generation_enrollments(db)
    form = {
        "competence": _current_competence(),
        "enrollment_ids": [str(item.id) for item in enrollments],
    }
    return _render_generation(request, db, form=form)


@router.post("/financeiro/gerar/previa")
def generation_preview(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(generation_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = GenerationForm.model_validate(payload)
        preview = invoice_service.generation_preview(
            db, data.competence, data.enrollment_ids
        )
    except ValidationError as exc:
        return _render_generation(
            request,
            db,
            form=payload,
            errors=form_errors(exc),
            status_code=400,
        )
    except DomainError as exc:
        return _render_generation(
            request,
            db,
            form=payload,
            errors={"_form": exc.message},
            status_code=400,
        )
    return _render_generation(
        request,
        db,
        form={
            "competence": data.competence,
            "enrollment_ids": [str(value) for value in data.enrollment_ids],
        },
        preview=preview,
    )


@router.post("/financeiro/gerar")
def generate_invoices(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(generation_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = GenerationForm.model_validate(payload)
        result = invoice_service.generate_invoices(
            db, data.competence, data.enrollment_ids, client_ip(request)
        )
    except ValidationError as exc:
        return _render_generation(
            request, db, form=payload, errors=form_errors(exc), status_code=400
        )
    except DomainError as exc:
        return _render_generation(
            request,
            db,
            form=payload,
            errors={"_form": exc.message},
            status_code=400,
        )
    return render(
        request,
        "finance/generated.html",
        result=result,
        competence_label=competence_label(result.competence),
    )


def _render_invoice_detail(
    request: Request,
    db: Session,
    invoice_id: int,
    *,
    form: dict[str, Any] | None = None,
    errors: dict[str, str] | None = None,
    status_code: int = 200,
):
    invoice = invoice_service.get_invoice(db, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404)
    view = invoice_service.view_for_invoice(db, invoice)
    payments = payment_service.payments_for_invoice(db, invoice.id)
    payment_form = form
    if payment_form is None:
        payment_form = payment_defaults()
        if view.balance_cents > 0:
            payment_form["amount_cents"] = format_cents_for_input(view.balance_cents)
    return render(
        request,
        "finance/detail.html",
        invoice=invoice,
        view=view,
        payments=payments,
        payment_form=payment_form,
        errors=errors or {},
        methods=PAYMENT_METHODS,
        status_code=status_code,
    )


@router.get("/financeiro/cobrancas/{invoice_id}")
def invoice_detail(
    request: Request, invoice_id: int, db: Session = Depends(get_db)
):
    return _render_invoice_detail(request, db, invoice_id)


@router.post("/financeiro/cobrancas/{invoice_id}/pagamentos")
def register_payment(
    request: Request,
    invoice_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(payment_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    if invoice_service.get_invoice(db, invoice_id) is None:
        raise HTTPException(status_code=404)
    try:
        data = PaymentForm.model_validate(payload)
        payment = payment_service.register_payment(
            db, invoice_id, data, client_ip(request)
        )
    except ValidationError as exc:
        return _render_invoice_detail(
            request,
            db,
            invoice_id,
            form=payload,
            errors=form_errors(exc),
            status_code=400,
        )
    except DomainError as exc:
        return _render_invoice_detail(
            request,
            db,
            invoice_id,
            form=payload,
            errors={"_form": exc.message},
            status_code=400,
        )

    flash(
        request,
        f"Pagamento registrado. Recibo nº {payment.receipt.number if payment.receipt else '—'}.",
        "success",
    )
    return redirect(f"/financeiro/cobrancas/{invoice_id}")


@router.post("/financeiro/pagamentos/{payment_id}/estornar")
def reverse_payment(
    request: Request,
    payment_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(reversal_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    payment = db.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(status_code=404)
    invoice_id = payment.invoice_id
    try:
        data = ReversalForm.model_validate(payload)
        payment_service.reverse_payment(
            db, payment_id, data.reason, client_ip(request)
        )
    except ValidationError as exc:
        flash(request, form_errors(exc).get("_form", "Informe o motivo do estorno."), "danger")
        return redirect(f"/financeiro/cobrancas/{invoice_id}")
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect(f"/financeiro/cobrancas/{invoice_id}")

    flash(request, "Pagamento estornado e recibo cancelado.", "info")
    return redirect(f"/financeiro/cobrancas/{invoice_id}")


@router.get("/financeiro/recibos")
def receipts_list(
    request: Request,
    q: str = "",
    status: str = "all",
    page: int = 1,
    db: Session = Depends(get_db),
):
    result = receipt_service.list_receipts(db, q=q, status=status, page=page)
    return render(
        request,
        "finance/receipts.html",
        page_obj=result,
        q=q,
        status=status,
    )


@router.get("/financeiro/recibos/configuracao")
def institution_settings(
    request: Request, db: Session = Depends(get_db)
):
    return render(
        request,
        "finance/institution.html",
        form=institution_values(institution_service.get_institution(db)),
        errors={},
    )


@router.post("/financeiro/recibos/configuracao")
def update_institution(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(institution_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = InstitutionForm.model_validate(payload)
    except ValidationError as exc:
        return render(
            request,
            "finance/institution.html",
            form=payload,
            errors=form_errors(exc),
            status_code=400,
        )
    institution_service.update_institution(db, data, client_ip(request))
    flash(request, "Dados da instituição atualizados.", "success")
    return redirect("/financeiro/recibos/configuracao")


@router.get("/financeiro/recibos/{receipt_id}")
def receipt_pdf(
    request: Request,
    receipt_id: int,
    download: int = 0,
    db: Session = Depends(get_db),
):
    receipt = receipt_service.get_receipt(db, receipt_id)
    if receipt is None:
        raise HTTPException(status_code=404)
    content = receipt_service.build_receipt_pdf(receipt)
    disposition = "attachment" if download else "inline"
    filename = f"recibo-{receipt.number:06d}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/financeiro/recibos/{receipt_id}/cancelar")
def cancel_receipt(
    request: Request,
    receipt_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(receipt_cancel_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = ReceiptCancelForm.model_validate(payload)
        receipt_service.cancel_receipt(
            db, receipt_id, data.reason, client_ip(request)
        )
    except ValidationError as exc:
        flash(
            request,
            form_errors(exc).get("_form", "Informe o motivo do cancelamento."),
            "danger",
        )
        return redirect("/financeiro/recibos")
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect("/financeiro/recibos")
    flash(request, "Recibo cancelado. O documento original foi preservado.", "info")
    return redirect("/financeiro/recibos")
