"""Rotas de turmas."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.cadastros import ClassForm
from app.schemas.common import WEEKDAY_LABELS
from app.services import class_service, course_service, enrollment_service, teacher_service
from app.services.errors import DomainError
from app.web import client_ip, csrf_error, csrf_is_valid, flash, redirect, render
from app.web_forms import class_payload, class_values, form_errors

router = APIRouter()


def _int_or_none(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _weekdays(form: dict) -> set[int]:
    result: set[int] = set()
    for value in form.get("weekdays", []) or []:
        number = _int_or_none(value)
        if number in WEEKDAY_LABELS:
            result.add(number)
    return result


def _render_form(
    request: Request,
    db: Session,
    *,
    form: dict,
    errors: dict[str, str] | None = None,
    class_group=None,
    status_code: int = 200,
):
    course_ids = set()
    teacher_ids = set()
    if class_group is not None:
        course_ids.add(class_group.course_id)
        if class_group.teacher_id is not None:
            teacher_ids.add(class_group.teacher_id)
    selected_course = _int_or_none(form.get("course_id"))
    if selected_course is not None:
        course_ids.add(selected_course)
    selected_teacher = _int_or_none(form.get("teacher_id"))
    if selected_teacher is not None:
        teacher_ids.add(selected_teacher)

    return render(
        request,
        "classes/form.html",
        form=form,
        errors=errors or {},
        class_group=class_group,
        is_edit=class_group is not None,
        courses=course_service.course_choices(db, include_ids=course_ids),
        teachers=teacher_service.teacher_choices(db, include_ids=teacher_ids),
        selected_weekdays=_weekdays(form),
        weekday_options=WEEKDAY_LABELS,
        status_code=status_code,
    )


@router.get("/turmas")
def list_classes(
    request: Request,
    q: str = "",
    status: str = "all",
    course_id: int | None = None,
    page: int = 1,
    db: Session = Depends(get_db),
):
    result = class_service.list_classes(
        db, q=q, status=status, course_id=course_id, page=page
    )
    return render(
        request,
        "classes/list.html",
        page_obj=result,
        q=q,
        status=status,
        selected_course_id=course_id,
        courses=course_service.course_choices(db),
        occupancies=enrollment_service.occupancy_map(
            db, [item.id for item in result.items]
        ),
    )


@router.get("/turmas/nova")
def new_class(request: Request, db: Session = Depends(get_db)):
    return _render_form(request, db, form={})


@router.post("/turmas/nova")
def create_class(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(class_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = ClassForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(
            request,
            db,
            form=payload,
            errors=form_errors(exc),
            status_code=400,
        )

    try:
        class_group = class_service.create_class(db, data, client_ip(request))
    except DomainError as exc:
        return _render_form(
            request,
            db,
            form=payload,
            errors={"_form": exc.message},
            status_code=400,
        )

    flash(request, "Turma cadastrada com sucesso.", "success")
    return redirect(f"/turmas/{class_group.id}")


@router.get("/turmas/{class_id}")
def class_detail(request: Request, class_id: int, db: Session = Depends(get_db)):
    class_group = class_service.get_class(db, class_id)
    if class_group is None:
        raise HTTPException(status_code=404)
    return render(
        request,
        "classes/detail.html",
        class_group=class_group,
        occupancy=enrollment_service.occupancy(db, class_group.id),
        enrollments=enrollment_service.class_enrollments(db, class_group.id),
    )


@router.get("/turmas/{class_id}/editar")
def edit_class(request: Request, class_id: int, db: Session = Depends(get_db)):
    class_group = class_service.get_class(db, class_id)
    if class_group is None:
        raise HTTPException(status_code=404)
    return _render_form(
        request, db, form=class_values(class_group), class_group=class_group
    )


@router.post("/turmas/{class_id}/editar")
def update_class(
    request: Request,
    class_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(class_payload),
    db: Session = Depends(get_db),
):
    class_group = class_service.get_class(db, class_id)
    if class_group is None:
        raise HTTPException(status_code=404)
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = ClassForm.model_validate(payload)
    except ValidationError as exc:
        return _render_form(
            request,
            db,
            form=payload,
            errors=form_errors(exc),
            class_group=class_group,
            status_code=400,
        )

    try:
        class_service.update_class(db, class_group, data, client_ip(request))
    except DomainError as exc:
        return _render_form(
            request,
            db,
            form=payload,
            errors={"_form": exc.message},
            class_group=class_group,
            status_code=400,
        )

    flash(request, "Dados da turma atualizados.", "success")
    return redirect(f"/turmas/{class_group.id}")


@router.post("/turmas/{class_id}/inativar")
def deactivate_class(
    request: Request,
    class_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    class_group = class_service.get_class(db, class_id)
    if class_group is None:
        raise HTTPException(status_code=404)
    try:
        class_service.set_class_active(db, class_group, False, client_ip(request))
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect(f"/turmas/{class_group.id}")
    flash(request, "Turma inativada.", "info")
    return redirect(f"/turmas/{class_group.id}")


@router.post("/turmas/{class_id}/reativar")
def reactivate_class(
    request: Request,
    class_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    class_group = class_service.get_class(db, class_id)
    if class_group is None:
        raise HTTPException(status_code=404)
    try:
        class_service.set_class_active(db, class_group, True, client_ip(request))
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect(f"/turmas/{class_group.id}")
    flash(request, "Turma reativada.", "success")
    return redirect(f"/turmas/{class_group.id}")
