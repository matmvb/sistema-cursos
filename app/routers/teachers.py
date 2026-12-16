"""Rotas de professores."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.cadastros import TeacherForm
from app.services import teacher_service
from app.services.errors import DomainError
from app.web import client_ip, csrf_error, csrf_is_valid, flash, redirect, render
from app.web_forms import form_errors, teacher_payload, teacher_values

router = APIRouter()


def _render_form(
    request: Request,
    *,
    form: dict,
    errors: dict[str, str] | None = None,
    teacher=None,
    status_code: int = 200,
):
    return render(
        request,
        "teachers/form.html",
        form=form,
        errors=errors or {},
        teacher=teacher,
        is_edit=teacher is not None,
        status_code=status_code,
    )


@router.get("/professores")
def list_teachers(
    request: Request,
    q: str = "",
    status: str = "all",
    page: int = 1,
    db: Session = Depends(get_db),
):
    result = teacher_service.list_teachers(db, q=q, status=status, page=page)
    return render(
        request, "teachers/list.html", page_obj=result, q=q, status=status
    )


@router.get("/professores/novo")
def new_teacher(request: Request):
    return _render_form(request, form={})


@router.post("/professores/novo")
def create_teacher(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(teacher_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = TeacherForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(request, form=payload, errors=form_errors(exc), status_code=400)

    teacher = teacher_service.create_teacher(db, data, client_ip(request))
    flash(request, "Professor cadastrado com sucesso.", "success")
    return redirect(f"/professores/{teacher.id}")


@router.get("/professores/{teacher_id}")
def teacher_detail(
    request: Request, teacher_id: int, db: Session = Depends(get_db)
):
    teacher = teacher_service.get_teacher(db, teacher_id, with_classes=True)
    if teacher is None:
        raise HTTPException(status_code=404)
    return render(request, "teachers/detail.html", teacher=teacher)


@router.get("/professores/{teacher_id}/editar")
def edit_teacher(
    request: Request, teacher_id: int, db: Session = Depends(get_db)
):
    teacher = teacher_service.get_teacher(db, teacher_id)
    if teacher is None:
        raise HTTPException(status_code=404)
    return _render_form(request, form=teacher_values(teacher), teacher=teacher)


@router.post("/professores/{teacher_id}/editar")
def update_teacher(
    request: Request,
    teacher_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(teacher_payload),
    db: Session = Depends(get_db),
):
    teacher = teacher_service.get_teacher(db, teacher_id)
    if teacher is None:
        raise HTTPException(status_code=404)
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = TeacherForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(
            request,
            form=payload,
            errors=form_errors(exc),
            teacher=teacher,
            status_code=400,
        )

    teacher_service.update_teacher(db, teacher, data, client_ip(request))
    flash(request, "Dados do professor atualizados.", "success")
    return redirect(f"/professores/{teacher.id}")


@router.post("/professores/{teacher_id}/inativar")
def deactivate_teacher(
    request: Request,
    teacher_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    teacher = teacher_service.get_teacher(db, teacher_id)
    if teacher is None:
        raise HTTPException(status_code=404)
    try:
        teacher_service.set_teacher_active(db, teacher, False, client_ip(request))
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect(f"/professores/{teacher.id}")
    flash(request, "Professor inativado.", "info")
    return redirect(f"/professores/{teacher.id}")


@router.post("/professores/{teacher_id}/reativar")
def reactivate_teacher(
    request: Request,
    teacher_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    teacher = teacher_service.get_teacher(db, teacher_id)
    if teacher is None:
        raise HTTPException(status_code=404)
    teacher_service.set_teacher_active(db, teacher, True, client_ip(request))
    flash(request, "Professor reativado.", "success")
    return redirect(f"/professores/{teacher.id}")
