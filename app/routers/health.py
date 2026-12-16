"""Endpoint de saúde para scripts de inicialização e diagnóstico."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.database.session import database_status

router = APIRouter()


@router.get("/healthz")
def healthz():
    settings = get_settings()
    db = database_status()
    healthy = bool(db.get("ok")) and bool(db.get("revision"))
    payload = {
        "status": "ok" if healthy else "degraded",
        "app": settings.app_name,
        "version": settings.version,
        "database": {
            "ok": bool(db.get("ok")),
            "schema_revision": db.get("revision"),
        },
    }
    return JSONResponse(payload, status_code=200 if healthy else 503)
