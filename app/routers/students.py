"""Rotas de alunos."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.cadastros import StudentForm
from app.services import enrollment_service, guardian_service, student_service
from app.services.errors import DomainError
from app.web import client_ip, csrf_error, csrf_is_valid, flash, redirect, render
from app.web_forms import form_errors, student_payload, student_values

router = APIRouter()


def _selected_ids(form: dict) -> set[int]:
    selected: set[int] = set()
    for value in form.get("guardian_ids", []) or []:
        try:
            selected.add(int(value))
        except (TypeError, ValueError):
            continue
    return selected


def _render_form(
    request: Request,
    db: Session,
    *,
    form: dict,
    errors: dict[str, str] | None = None,
    student=None,
    status_code: int = 200,
):
    selected = _selected_ids(form)
    if student is not None:
        selected |= {link.guardian_id for link in student.guardian_links}
    return render(
        request,
        "students/form.html",
        form=form,
        errors=errors or {},
        student=student,
        is_edit=student is not None,
        guardians=guardian_service.guardian_choices(db, include_ids=selected),
        selected_guardians=selected,
        financial_selected=str(form.get("financial_guardian_id") or ""),
        status_code=status_code,
    )


@router.get("/alunos")
def list_students(
    request: Request,
    q: str = "",
    status: str = "all",
    page: int = 1,
    db: Session = Depends(get_db),
):
    result = student_service.list_students(db, q=q, status=status, page=page)
    return render(
        request,
        "students/list.html",
        page_obj=result,
        q=q,
        status=status,
    )


@router.get("/alunos/novo")
def new_student(request: Request, db: Session = Depends(get_db)):
    return _render_form(request, db, form={})


@router.post("/alunos/novo")
def create_student(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(student_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = StudentForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(
            request,
            db,
            form=payload,
            errors=form_errors(exc),
            status_code=400,
        )

    try:
        student = student_service.create_student(db, data, client_ip(request))
    except DomainError as exc:
        return _render_form(
            request,
            db,
            form=payload,
            errors={"_form": exc.message},
            status_code=400,
        )

    flash(request, "Aluno cadastrado com sucesso.", "success")
    return redirect(f"/alunos/{student.id}")


@router.get("/alunos/{student_id}")
def student_detail(
    request: Request, student_id: int, db: Session = Depends(get_db)
):
    student = student_service.get_student(db, student_id, with_links=True)
    if student is None:
        raise HTTPException(status_code=404)
    return render(
        request,
        "students/detail.html",
        student=student,
        enrollments=enrollment_service.student_enrollments(db, student.id),
    )


@router.get("/alunos/{student_id}/editar")
def edit_student(
    request: Request, student_id: int, db: Session = Depends(get_db)
):
    student = student_service.get_student(db, student_id, with_links=True)
    if student is None:
        raise HTTPException(status_code=404)
    return _render_form(
        request, db, form=student_values(student), student=student
    )


@router.post("/alunos/{student_id}/editar")
def update_student(
    request: Request,
    student_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(student_payload),
    db: Session = Depends(get_db),
):
    student = student_service.get_student(db, student_id, with_links=True)
    if student is None:
        raise HTTPException(status_code=404)
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = StudentForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(
            request,
            db,
            form=payload,
            errors=form_errors(exc),
            student=student,
            status_code=400,
        )

    try:
        student_service.update_student(db, student, data, client_ip(request))
    except DomainError as exc:
        return _render_form(
            request,
            db,
            form=payload,
            errors={"_form": exc.message},
            student=student,
            status_code=400,
        )

    flash(request, "Dados do aluno atualizados.", "success")
    return redirect(f"/alunos/{student.id}")


@router.post("/alunos/{student_id}/inativar")
def deactivate_student(
    request: Request,
    student_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    student = student_service.get_student(db, student_id)
    if student is None:
        raise HTTPException(status_code=404)
    try:
        student_service.set_student_active(db, student, False, client_ip(request))
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect(f"/alunos/{student.id}")
    flash(request, "Aluno inativado. O histórico de vínculos foi preservado.", "info")
    return redirect(f"/alunos/{student.id}")


@router.post("/alunos/{student_id}/reativar")
def reactivate_student(
    request: Request,
    student_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    student = student_service.get_student(db, student_id)
    if student is None:
        raise HTTPException(status_code=404)
    student_service.set_student_active(db, student, True, client_ip(request))
    flash(request, "Aluno reativado.", "success")
    return redirect(f"/alunos/{student.id}")
