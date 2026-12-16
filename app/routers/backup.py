"""Administração de backups: visão geral, manual, verificação e restauração."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.finance import SAO_PAULO
from app.core.formatting import format_bytes
from app.core.maintenance import snapshot as maintenance_snapshot
from app.database.session import get_db
from app.services import backup_service
from app.web import client_ip, csrf_error, csrf_is_valid, flash, redirect, render

router = APIRouter()


def _sp_text(value) -> str:
    if value is None:
        return "—"
    return value.astimezone(SAO_PAULO).strftime("%d/%m/%Y às %H:%M")


def _record_views(settings, records):
    views = []
    for record in records:
        try:
            path = backup_service.record_path(settings, record)
            available = path.exists()
        except backup_service.BackupValidationError:
            available = False
        views.append(
            {
                "record": record,
                "available": available,
                "created_at_text": _sp_text(
                    backup_service.record_datetime(record)
                ),
            }
        )
    return views


def _summary_context(request: Request, settings):
    summary = backup_service.backup_summary(settings)
    summary["record_views"] = _record_views(settings, summary["records"])
    summary["last_auto_text"] = (
        _sp_text(backup_service.record_datetime(summary["last_auto"]))
        if summary["last_auto"]
        else "—"
    )
    summary["last_manual_text"] = (
        _sp_text(backup_service.record_datetime(summary["last_manual"]))
        if summary["last_manual"]
        else "—"
    )
    for event in summary["events"]:
        try:
            event["timestamp_text"] = _sp_text(
                backup_service.parse_timestamp(event.get("timestamp"))
            )
        except Exception:
            event["timestamp_text"] = str(event.get("timestamp") or "—")
    summary["next_run_text"] = _sp_text(summary["next_run"])
    summary["schedule_text"] = (
        f"{settings.backup_hour:02d}:{settings.backup_minute:02d} America/Sao_Paulo"
    )
    summary["total_size_text"] = format_bytes(int(summary["total_size"]))
    summary["free_space_text"] = format_bytes(int(summary["free_space"]))
    summary["backup_root"] = str(settings.effective_backup_dir)
    return summary


@router.get("/backup")
def backup_page(request: Request):
    settings = get_settings()
    return render(
        request,
        "backup/index.html",
        summary=_summary_context(request, settings),
        type_labels=backup_service.BACKUP_TYPES,
        maintenance=maintenance_snapshot(),
    )


@router.post("/backup/manual")
def manual_backup(
    request: Request,
    csrf_token: str = Form(""),
    description: str = Form(""),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    settings = get_settings()
    try:
        record = backup_service.create_backup(
            settings, "manual", description, ip_address=client_ip(request)
        )
    except backup_service.BackupError as exc:
        flash(request, f"Não foi possível gerar o backup: {exc}", "danger")
    else:
        flash(
            request,
            f"Backup manual gerado e validado ({format_bytes(record['size_bytes'])}).",
            "success",
        )
    return redirect("/backup")


@router.post("/backup/{record_id}/verificar")
def verify_backup(
    request: Request,
    record_id: str,
    csrf_token: str = Form(""),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    settings = get_settings()
    try:
        backup_service.verify_backup(settings, record_id, ip_address=client_ip(request))
    except backup_service.BackupError as exc:
        flash(request, f"Backup inválido: {exc}", "danger")
    else:
        flash(request, "Backup verificado: hash e integridade estão corretos.", "success")
    return redirect("/backup")


@router.get("/backup/{record_id}/restaurar")
def restore_page(request: Request, record_id: str):
    settings = get_settings()
    record = backup_service.get_record(settings, record_id)
    if record is None:
        raise HTTPException(status_code=404)
    try:
        available = backup_service.record_path(settings, record).exists()
    except backup_service.BackupValidationError:
        available = False
    record["created_at_text"] = _sp_text(
        backup_service.record_datetime(record)
    )
    return render(
        request,
        "backup/restore.html",
        record=record,
        available=available,
        type_labels=backup_service.BACKUP_TYPES,
        maintenance=maintenance_snapshot(),
    )


@router.post("/backup/{record_id}/restaurar")
def restore_backup(
    request: Request,
    record_id: str,
    csrf_token: str = Form(""),
    confirmation: str = Form(""),
    db: Session = Depends(get_db),
):
    if not csrf_is_valid(request, csrf_token):
        return csrf_error(request)
    settings = get_settings()
    # A sessão da requisição não pode manter um handle do SQLite durante a
    # substituição do arquivo no Windows.
    db.rollback()
    db.close()
    try:
        backup_service.restore_backup(
            settings,
            record_id,
            confirmation,
            ip_address=client_ip(request),
        )
    except backup_service.BackupError as exc:
        flash(request, f"A restauração não foi concluída: {exc}", "danger")
        return redirect(f"/backup/{record_id}/restaurar")
    flash(request, "Backup restaurado e validado com sucesso.", "success")
    return redirect("/backup")
