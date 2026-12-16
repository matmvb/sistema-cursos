"""Rotas de cursos."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.cadastros import CourseForm
from app.services import course_service
from app.services.errors import DomainError
from app.web import client_ip, csrf_error, csrf_is_valid, flash, redirect, render
from app.web_forms import course_payload, course_values, form_errors

router = APIRouter()


def _render_form(
    request: Request,
    *,
    form: dict,
    errors: dict[str, str] | None = None,
    course=None,
    status_code: int = 200,
):
    return render(
        request,
        "courses/form.html",
        form=form,
        errors=errors or {},
        course=course,
        is_edit=course is not None,
        status_code=status_code,
    )


@router.get("/cursos")
def list_courses(
    request: Request,
    q: str = "",
    status: str = "all",
    page: int = 1,
    db: Session = Depends(get_db),
):
    result = course_service.list_courses(db, q=q, status=status, page=page)
    return render(
        request, "courses/list.html", page_obj=result, q=q, status=status
    )


@router.get("/cursos/novo")
def new_course(request: Request):
    return _render_form(request, form={})


@router.post("/cursos/novo")
def create_course(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(course_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = CourseForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(request, form=payload, errors=form_errors(exc), status_code=400)

    try:
        course = course_service.create_course(db, data, client_ip(request))
    except DomainError as exc:
        return _render_form(
            request, form=payload, errors={"_form": exc.message}, status_code=400
        )

    flash(request, "Curso cadastrado com sucesso.", "success")
    return redirect(f"/cursos/{course.id}")


@router.get("/cursos/{course_id}")
def course_detail(request: Request, course_id: int, db: Session = Depends(get_db)):
    course = course_service.get_course(db, course_id, with_classes=True)
    if course is None:
        raise HTTPException(status_code=404)
    return render(request, "courses/detail.html", course=course)


@router.get("/cursos/{course_id}/editar")
def edit_course(request: Request, course_id: int, db: Session = Depends(get_db)):
    course = course_service.get_course(db, course_id)
    if course is None:
        raise HTTPException(status_code=404)
    return _render_form(request, form=course_values(course), course=course)


@router.post("/cursos/{course_id}/editar")
def update_course(
    request: Request,
    course_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(course_payload),
    db: Session = Depends(get_db),
):
    course = course_service.get_course(db, course_id)
    if course is None:
        raise HTTPException(status_code=404)
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = CourseForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(
            request,
            form=payload,
            errors=form_errors(exc),
            course=course,
            status_code=400,
        )

    try:
        course_service.update_course(db, course, data, client_ip(request))
    except DomainError as exc:
        return _render_form(
            request,
            form=payload,
            errors={"_form": exc.message},
            course=course,
            status_code=400,
        )

    flash(request, "Dados do curso atualizados.", "success")
    return redirect(f"/cursos/{course.id}")


@router.post("/cursos/{course_id}/inativar")
def deactivate_course(
    request: Request,
    course_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    course = course_service.get_course(db, course_id)
    if course is None:
        raise HTTPException(status_code=404)
    try:
        course_service.set_course_active(db, course, False, client_ip(request))
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect(f"/cursos/{course.id}")
    flash(request, "Curso inativado.", "info")
    return redirect(f"/cursos/{course.id}")


@router.post("/cursos/{course_id}/reativar")
def reactivate_course(
    request: Request,
    course_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    course = course_service.get_course(db, course_id)
    if course is None:
        raise HTTPException(status_code=404)
    course_service.set_course_active(db, course, True, client_ip(request))
    flash(request, "Curso reativado.", "success")
    return redirect(f"/cursos/{course.id}")
