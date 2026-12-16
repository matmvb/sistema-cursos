"""Rotas de responsáveis."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.cadastros import GuardianForm
from app.services import guardian_service
from app.services.errors import DomainError
from app.web import client_ip, csrf_error, csrf_is_valid, flash, redirect, render
from app.web_forms import form_errors, guardian_payload, guardian_values

router = APIRouter()


def _render_form(
    request: Request,
    *,
    form: dict,
    errors: dict[str, str] | None = None,
    guardian=None,
    status_code: int = 200,
):
    return render(
        request,
        "guardians/form.html",
        form=form,
        errors=errors or {},
        guardian=guardian,
        is_edit=guardian is not None,
        status_code=status_code,
    )


@router.get("/responsaveis")
def list_guardians(
    request: Request,
    q: str = "",
    status: str = "all",
    page: int = 1,
    db: Session = Depends(get_db),
):
    result = guardian_service.list_guardians(db, q=q, status=status, page=page)
    return render(
        request,
        "guardians/list.html",
        page_obj=result,
        q=q,
        status=status,
    )


@router.get("/responsaveis/novo")
def new_guardian(request: Request):
    return _render_form(request, form={})


@router.post("/responsaveis/novo")
def create_guardian(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(guardian_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = GuardianForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(request, form=payload, errors=form_errors(exc), status_code=400)

    try:
        guardian = guardian_service.create_guardian(db, data, client_ip(request))
    except DomainError as exc:
        return _render_form(
            request, form=payload, errors={"_form": exc.message}, status_code=400
        )

    flash(request, "Responsável cadastrado com sucesso.", "success")
    return redirect(f"/responsaveis/{guardian.id}")


@router.get("/responsaveis/{guardian_id}")
def guardian_detail(
    request: Request, guardian_id: int, db: Session = Depends(get_db)
):
    guardian = guardian_service.get_guardian(db, guardian_id, with_links=True)
    if guardian is None:
        raise HTTPException(status_code=404)
    return render(
        request,
        "guardians/detail.html",
        guardian=guardian,
        linked_students=[link.student for link in guardian.student_links],
    )


@router.get("/responsaveis/{guardian_id}/editar")
def edit_guardian(
    request: Request, guardian_id: int, db: Session = Depends(get_db)
):
    guardian = guardian_service.get_guardian(db, guardian_id)
    if guardian is None:
        raise HTTPException(status_code=404)
    return _render_form(request, form=guardian_values(guardian), guardian=guardian)


@router.post("/responsaveis/{guardian_id}/editar")
def update_guardian(
    request: Request,
    guardian_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(guardian_payload),
    db: Session = Depends(get_db),
):
    guardian = guardian_service.get_guardian(db, guardian_id)
    if guardian is None:
        raise HTTPException(status_code=404)
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = GuardianForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(
            request,
            form=payload,
            errors=form_errors(exc),
            guardian=guardian,
            status_code=400,
        )

    try:
        guardian_service.update_guardian(db, guardian, data, client_ip(request))
    except DomainError as exc:
        return _render_form(
            request,
            form=payload,
            errors={"_form": exc.message},
            guardian=guardian,
            status_code=400,
        )

    flash(request, "Dados do responsável atualizados.", "success")
    return redirect(f"/responsaveis/{guardian.id}")


@router.post("/responsaveis/{guardian_id}/inativar")
def deactivate_guardian(
    request: Request,
    guardian_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    guardian = guardian_service.get_guardian(db, guardian_id)
    if guardian is None:
        raise HTTPException(status_code=404)
    try:
        guardian_service.set_guardian_active(db, guardian, False, client_ip(request))
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect(f"/responsaveis/{guardian.id}")
    flash(request, "Responsável inativado.", "info")
    return redirect(f"/responsaveis/{guardian.id}")


@router.post("/responsaveis/{guardian_id}/reativar")
def reactivate_guardian(
    request: Request,
    guardian_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    guardian = guardian_service.get_guardian(db, guardian_id)
    if guardian is None:
        raise HTTPException(status_code=404)
    guardian_service.set_guardian_active(db, guardian, True, client_ip(request))
    flash(request, "Responsável reativado.", "success")
    return redirect(f"/responsaveis/{guardian.id}")
