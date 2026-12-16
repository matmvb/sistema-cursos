"""Rotas de matrículas, situações e transferências."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.enrollment import (
    STATUS_ACTIVE,
    STATUS_LABELS,
    STATUSES,
    TERMINAL_STATUSES,
    can_transition,
    status_label,
)
from app.database.session import get_db
from app.models import CourseClass
from app.schemas.common import format_cents_for_input
from app.schemas.enrollment import (
    EnrollmentEditForm,
    EnrollmentForm,
    StatusChangeForm,
    TransferForm,
)
from app.services import course_service, enrollment_service
from app.services.errors import DomainError
from app.web import client_ip, csrf_error, csrf_is_valid, flash, redirect, render
from app.web_forms import (
    enrollment_edit_payload,
    enrollment_payload,
    enrollment_values,
    form_errors,
    status_payload,
    transfer_payload,
    transfer_values,
)

router = APIRouter()


def _form_context(
    db: Session,
    *,
    course_id: int | None = None,
    include_class_ids: set[int] | None = None,
) -> dict[str, Any]:
    classes = enrollment_service.class_choices(
        db, course_id=course_id, include_ids=include_class_ids
    )
    occupancies = enrollment_service.occupancy_map(db, [item.id for item in classes])
    return {
        "students": enrollment_service.student_choices(db),
        "courses": course_service.course_choices(db),
        "classes": classes,
        "occupancies": occupancies,
    }


def _render_create(
    request: Request,
    db: Session,
    *,
    form: dict[str, Any],
    errors: dict[str, str] | None = None,
    status_code: int = 200,
):
    course_id = None
    try:
        course_id = int(form.get("course_id"))
    except (TypeError, ValueError):
        pass
    context = _form_context(db, course_id=course_id)
    return render(
        request,
        "enrollments/form.html",
        form=form,
        errors=errors or {},
        status_code=status_code,
        **context,
    )


@router.get("/matriculas")
def list_enrollments(
    request: Request,
    q: str = "",
    status: str = "all",
    course_id: int | None = None,
    class_id: int | None = None,
    page: int = 1,
    db: Session = Depends(get_db),
):
    result = enrollment_service.list_enrollments(
        db,
        q=q,
        status=status,
        course_id=course_id,
        class_id=class_id,
        page=page,
    )
    return render(
        request,
        "enrollments/list.html",
        page_obj=result,
        q=q,
        status=status,
        selected_course_id=course_id,
        selected_class_id=class_id,
        courses=course_service.course_choices(db),
        classes=enrollment_service.class_choices(db),
    )


@router.get("/matriculas/nova")
def new_enrollment(
    request: Request,
    student_id: int | None = None,
    class_id: int | None = None,
    db: Session = Depends(get_db),
):
    initial_course = ""
    initial_value = ""
    if class_id is not None:
        class_group = db.get(CourseClass, class_id)
        if class_group is not None:
            initial_course = class_group.course_id
            initial_value = format_cents_for_input(
                class_group.course.default_price_cents
            )
    form = {
        "student_id": student_id or "",
        "course_id": initial_course,
        "class_id": class_id or "",
        "enrollment_date": date.today().isoformat(),
        "start_date": date.today().isoformat(),
        "contracted_value_cents": initial_value,
        "discount_type": "fixed",
        "discount_value": "0",
        "due_day": "10",
        "notes": "",
        "override_justification": "",
    }
    return _render_create(request, db, form=form)


@router.post("/matriculas/nova")
def create_enrollment(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(enrollment_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = EnrollmentForm.model_validate(payload)
    except ValidationError as exc:
        return _render_create(
            request, db, form=payload, errors=form_errors(exc), status_code=400
        )

    try:
        enrollment = enrollment_service.create_enrollment(
            db, data, client_ip(request)
        )
    except DomainError as exc:
        return _render_create(
            request, db, form=payload, errors={"_form": exc.message}, status_code=400
        )

    flash(request, "Matrícula cadastrada com sucesso.", "success")
    return redirect(f"/matriculas/{enrollment.id}")


@router.get("/matriculas/{enrollment_id}")
def enrollment_detail(
    request: Request, enrollment_id: int, db: Session = Depends(get_db)
):
    enrollment = enrollment_service.get_enrollment(db, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=404)
    occup = enrollment_service.occupancy(db, enrollment.class_id)
    history = enrollment_service.history_entries(db, enrollment.id)
    transitions = [
        {"value": status, "label": STATUS_LABELS[status]}
        for status in STATUSES
        if can_transition(enrollment.status, status)
    ]
    return render(
        request,
        "enrollments/detail.html",
        enrollment=enrollment,
        occupancy=occup,
        history=history,
        transitions=transitions,
        status_label=status_label(enrollment.status),
        is_terminal=enrollment.status in TERMINAL_STATUSES,
    )


@router.get("/matriculas/{enrollment_id}/editar")
def edit_enrollment(
    request: Request, enrollment_id: int, db: Session = Depends(get_db)
):
    enrollment = enrollment_service.get_enrollment(db, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=404)
    if enrollment.status in TERMINAL_STATUSES:
        flash(request, "Matrícula cancelada ou concluída não pode ser alterada.", "warning")
        return redirect(f"/matriculas/{enrollment.id}")
    return render(
        request,
        "enrollments/edit.html",
        enrollment=enrollment,
        form=enrollment_values(enrollment),
        errors={},
    )


@router.post("/matriculas/{enrollment_id}/editar")
def update_enrollment(
    request: Request,
    enrollment_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(enrollment_edit_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    enrollment = enrollment_service.get_enrollment(db, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=404)
    try:
        data = EnrollmentEditForm.model_validate(payload)
    except ValidationError as exc:
        return render(
            request,
            "enrollments/edit.html",
            enrollment=enrollment,
            form=payload,
            errors=form_errors(exc),
            status_code=400,
        )

    try:
        enrollment_service.update_enrollment(
            db, enrollment.id, data, client_ip(request)
        )
    except DomainError as exc:
        return render(
            request,
            "enrollments/edit.html",
            enrollment=enrollment,
            form=payload,
            errors={"_form": exc.message},
            status_code=400,
        )

    flash(request, "Matrícula atualizada. O histórico foi preservado.", "success")
    return redirect(f"/matriculas/{enrollment.id}")


@router.post("/matriculas/{enrollment_id}/situacao")
def change_status(
    request: Request,
    enrollment_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(status_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = StatusChangeForm.model_validate(payload)
    except ValidationError as exc:
        flash(request, form_errors(exc).get("_form", "Situação inválida."), "danger")
        return redirect(f"/matriculas/{enrollment_id}")

    try:
        enrollment_service.change_status(
            db,
            enrollment_id,
            data.status,
            data.justification,
            client_ip(request),
        )
    except DomainError as exc:
        flash(request, exc.message, "danger")
        return redirect(f"/matriculas/{enrollment_id}")

    flash(request, "Situação da matrícula atualizada.", "success")
    return redirect(f"/matriculas/{enrollment_id}")


@router.get("/matriculas/{enrollment_id}/transferir")
def transfer_page(
    request: Request, enrollment_id: int, db: Session = Depends(get_db)
):
    enrollment = enrollment_service.get_enrollment(db, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=404)
    if enrollment.status != STATUS_ACTIVE:
        flash(request, "Somente matrícula ativa pode ser transferida.", "warning")
        return redirect(f"/matriculas/{enrollment.id}")

    targets = enrollment_service.class_choices(
        db, course_id=enrollment.course_id, include_ids=None
    )
    targets = [item for item in targets if item.id != enrollment.class_id]
    occupancies = enrollment_service.occupancy_map(db, [item.id for item in targets])
    return render(
        request,
        "enrollments/transfer.html",
        enrollment=enrollment,
        classes=targets,
        occupancies=occupancies,
        form=transfer_values(enrollment, date.today()),
        errors={},
    )


@router.post("/matriculas/{enrollment_id}/transferir")
def transfer_enrollment(
    request: Request,
    enrollment_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(transfer_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    enrollment = enrollment_service.get_enrollment(db, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=404)

    try:
        data = TransferForm.model_validate(payload)
    except ValidationError as exc:
        targets = enrollment_service.class_choices(
            db, course_id=enrollment.course_id
        )
        targets = [item for item in targets if item.id != enrollment.class_id]
        return render(
            request,
            "enrollments/transfer.html",
            enrollment=enrollment,
            classes=targets,
            occupancies=enrollment_service.occupancy_map(
                db, [item.id for item in targets]
            ),
            form=payload,
            errors=form_errors(exc),
            status_code=400,
        )

    try:
        enrollment_service.transfer_enrollment(
            db, enrollment.id, data, client_ip(request)
        )
    except DomainError as exc:
        targets = enrollment_service.class_choices(
            db, course_id=enrollment.course_id
        )
        targets = [item for item in targets if item.id != enrollment.class_id]
        return render(
            request,
            "enrollments/transfer.html",
            enrollment=enrollment,
            classes=targets,
            occupancies=enrollment_service.occupancy_map(
                db, [item.id for item in targets]
            ),
            form=payload,
            errors={"_form": exc.message},
            status_code=400,
        )

    flash(request, "Transferência realizada. O histórico anterior foi preservado.", "success")
    return redirect(f"/matriculas/{enrollment.id}")
