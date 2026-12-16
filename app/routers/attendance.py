"""Rotas de aulas, frequência e históricos."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.attendance import (
    ATTENDANCE_LABELS,
    ATTENDANCE_STATUSES,
    ATTENDANCE_TONES,
    SESSION_CANCELLED,
    SESSION_STATUS_LABELS,
    SESSION_STATUS_TONES,
)
from app.core.finance import today_sao_paulo
from app.database.session import get_db
from app.schemas.attendance import AttendanceSessionForm
from app.services import (
    attendance_service,
    class_service,
    enrollment_service,
    student_service,
)
from app.services.errors import DomainError
from app.web import client_ip, csrf_error, csrf_is_valid, flash, redirect, render
from app.web_forms import (
    attendance_payload,
    form_errors,
    session_payload,
    session_values,
)

router = APIRouter()


def _classes(db: Session, include_id: int | None = None):
    choices = enrollment_service.class_choices(db)
    if include_id is not None and all(item.id != include_id for item in choices):
        from app.models import CourseClass

        current = db.get(CourseClass, include_id)
        if current is not None:
            choices.append(current)
    return choices


def _render_session_form(
    request: Request,
    db: Session,
    *,
    form: dict[str, Any],
    errors: dict[str, str] | None = None,
    session=None,
    status_code: int = 200,
):
    return render(
        request,
        "attendance/session_form.html",
        form=form,
        errors=errors or {},
        session=session,
        is_edit=session is not None,
        classes=_classes(db, session.class_id if session else None),
        today=today_sao_paulo().isoformat(),
        status_code=status_code,
    )


@router.get("/frequencia")
def overview(request: Request, db: Session = Depends(get_db)):
    today = today_sao_paulo()
    summary = attendance_service.overview(db, today)
    return render(
        request,
        "attendance/overview.html",
        summary=summary,
        classes=enrollment_service.class_choices(db),
        today=today,
        session_status_labels=SESSION_STATUS_LABELS,
        session_status_tones=SESSION_STATUS_TONES,
    )


@router.get("/frequencia/turmas/{class_id}")
def class_overview(
    request: Request, class_id: int, db: Session = Depends(get_db)
):
    class_group = class_service.get_class(db, class_id)
    if class_group is None:
        raise HTTPException(status_code=404)
    sessions = attendance_service.list_class_sessions(db, class_id)
    stats = {
        session.id: attendance_service.lesson_stats(db, session.id)
        for session in sessions
    }
    summary = attendance_service.attendance_summary(db, class_id=class_id)
    return render(
        request,
        "attendance/class_detail.html",
        class_group=class_group,
        sessions=sessions,
        stats=stats,
        summary=summary,
        session_status_labels=SESSION_STATUS_LABELS,
        session_status_tones=SESSION_STATUS_TONES,
    )


@router.get("/frequencia/turmas/{class_id}/relatorio")
def class_report(
    request: Request,
    class_id: int,
    start: str = "",
    end: str = "",
    db: Session = Depends(get_db),
):
    from app.schemas.common import parse_date

    class_group = class_service.get_class(db, class_id)
    if class_group is None:
        raise HTTPException(status_code=404)
    start_date = parse_date(start, label="Data inicial")
    end_date = parse_date(end, label="Data final")
    rows = attendance_service.class_report(
        db, class_id, start=start_date, end=end_date
    )
    summary = attendance_service.attendance_summary(
        db, class_id=class_id, start=start_date, end=end_date
    )
    return render(
        request,
        "attendance/class_report.html",
        class_group=class_group,
        rows=rows,
        summary=summary,
        start=start,
        end=end,
    )


@router.get("/frequencia/aulas/nova")
def new_session(request: Request, class_id: int | None = None, db: Session = Depends(get_db)):
    form = {
        "class_id": class_id or "",
        "date": today_sao_paulo().isoformat(),
        "start_time": "",
        "end_time": "",
        "description": "",
        "notes": "",
        "status": "scheduled",
    }
    return _render_session_form(request, db, form=form)


@router.post("/frequencia/aulas/nova")
def create_session(
    request: Request,
    csrf_token: str = Form(""),
    payload: dict = Depends(session_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    try:
        data = AttendanceSessionForm.model_validate(payload)
    except ValidationError as exc:
        return _render_session_form(
            request, db, form=payload, errors=form_errors(exc), status_code=400
        )
    try:
        session = attendance_service.create_session(
            db, data, client_ip(request)
        )
    except DomainError as exc:
        return _render_session_form(
            request,
            db,
            form=payload,
            errors={"_form": exc.message},
            status_code=400,
        )
    flash(request, "Aula cadastrada com sucesso.", "success")
    return redirect(f"/frequencia/aulas/{session.id}")


@router.get("/frequencia/aulas/{session_id}")
def session_page(
    request: Request, session_id: int, db: Session = Depends(get_db)
):
    session = attendance_service.get_session(db, session_id)
    if session is None:
        raise HTTPException(status_code=404)
    return _render_session(
        request, db, session, rows=attendance_service.roster(db, session)
    )


def _render_session(
    request: Request,
    db: Session,
    session,
    *,
    rows=None,
    errors: dict[str, str] | None = None,
    status_code: int = 200,
):
    rows = rows if rows is not None else attendance_service.roster(db, session)
    return render(
        request,
        "attendance/session.html",
        session=session,
        rows=rows,
        stats=attendance_service.lesson_stats(db, session.id),
        errors=errors or {},
        attendance_labels=ATTENDANCE_LABELS,
        attendance_statuses=ATTENDANCE_STATUSES,
        attendance_tones=ATTENDANCE_TONES,
        session_status_labels=SESSION_STATUS_LABELS,
        session_status_tones=SESSION_STATUS_TONES,
        can_edit=session.status != SESSION_CANCELLED and session.status != "cancelled",
        status_code=status_code,
    )


@router.post("/frequencia/aulas/{session_id}")
def save_attendance(
    request: Request,
    session_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(attendance_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    session = attendance_service.get_session(db, session_id)
    if session is None:
        raise HTTPException(status_code=404)

    student_ids = payload.get("student_ids", []) or []
    statuses = payload.get("statuses", []) or []
    notes = payload.get("notes", []) or []
    if not (len(student_ids) == len(statuses) == len(notes)):
        return _render_session(
            request,
            db,
            session,
            errors={"_form": "Os dados da lista de frequência estão incompletos."},
            status_code=400,
        )
    entries = [
        {"student_id": student_id, "status": status, "notes": note}
        for student_id, status, note in zip(student_ids, statuses, notes)
    ]
    try:
        result = attendance_service.save_attendance(
            db,
            session_id,
            entries,
            payload.get("justification", ""),
            client_ip(request),
        )
    except DomainError as exc:
        return _render_session(
            request,
            db,
            session,
            errors={"_form": exc.message},
            status_code=400,
        )

    flash(
        request,
        f"Frequência salva: {result['created']} novo(s) e "
        f"{result['updated']} corrigido(s).",
        "success",
    )
    return redirect(f"/frequencia/aulas/{session.id}")


@router.get("/frequencia/aulas/{session_id}/editar")
def edit_session(
    request: Request, session_id: int, db: Session = Depends(get_db)
):
    session = attendance_service.get_session(db, session_id)
    if session is None:
        raise HTTPException(status_code=404)
    if session.status == SESSION_CANCELLED:
        flash(request, "Aula cancelada não pode ser editada.", "warning")
        return redirect(f"/frequencia/aulas/{session.id}")
    return _render_session_form(
        request, db, form=session_values(session), session=session
    )


@router.post("/frequencia/aulas/{session_id}/editar")
def update_session(
    request: Request,
    session_id: int,
    csrf_token: str = Form(""),
    payload: dict = Depends(session_payload),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    session = attendance_service.get_session(db, session_id)
    if session is None:
        raise HTTPException(status_code=404)
    try:
        data = AttendanceSessionForm.model_validate(payload)
    except ValidationError as exc:
        return _render_session_form(
            request,
            db,
            form=payload,
            errors=form_errors(exc),
            session=session,
            status_code=400,
        )
    try:
        attendance_service.update_session(
            db, session, data, client_ip(request)
        )
    except DomainError as exc:
        return _render_session_form(
            request,
            db,
            form=payload,
            errors={"_form": exc.message},
            session=session,
            status_code=400,
        )
    flash(request, "Aula atualizada.", "success")
    return redirect(f"/frequencia/aulas/{session.id}")


@router.post("/frequencia/aulas/{session_id}/cancelar")
def cancel_session(
    request: Request,
    session_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    session = attendance_service.get_session(db, session_id)
    if session is None:
        raise HTTPException(status_code=404)
    attendance_service.cancel_session(db, session, client_ip(request))
    flash(request, "Aula cancelada. O histórico foi preservado.", "info")
    return redirect(f"/frequencia/aulas/{session.id}")


@router.get("/frequencia/alunos/{student_id}")
def student_history(
    request: Request,
    student_id: int,
    class_id: int | None = None,
    start: str = "",
    end: str = "",
    db: Session = Depends(get_db),
):
    from app.schemas.common import parse_date

    student = student_service.get_student(db, student_id, with_links=True)
    if student is None:
        raise HTTPException(status_code=404)
    start_date = parse_date(start, label="Data inicial")
    end_date = parse_date(end, label="Data final")
    records, summary = attendance_service.student_history(
        db,
        student_id,
        class_id=class_id,
        start=start_date,
        end=end_date,
    )
    return render(
        request,
        "attendance/student.html",
        student=student,
        records=records,
        summary=summary,
        classes=enrollment_service.class_choices(db),
        selected_class_id=class_id,
        start=start,
        end=end,
        attendance_labels=ATTENDANCE_LABELS,
        attendance_tones=ATTENDANCE_TONES,
    )
