"""Painel principal com dados reais."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.dashboard_service import build_dashboard
from app.web import render

router = APIRouter()


@router.get("/")
def dashboard(request: Request, db: Session = Depends(get_db)):
    return render(request, "dashboard.html", **build_dashboard(db))
