"""Página de informações locais do sistema."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.core.formatting import format_bytes
from app.services.system_service import server_information
from app.web import render

router = APIRouter()


@router.get("/servidor")
def server_page(request: Request):
    settings = get_settings()
    started_at: datetime = request.app.state.started_at
    info = server_information(settings, started_at)
    info["database_size_human"] = format_bytes(int(info["database_size"]))
    info["started_at_display"] = started_at.astimezone().strftime("%d/%m/%Y às %H:%M")
    return render(request, "server_info.html", info=info)
