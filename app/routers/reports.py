"""Rotas da área de relatórios: catálogo, prévia e exportações."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.finance import today_sao_paulo
from app.core.reports import get_report, reports_by_category
from app.database.session import get_db
from app.services import institution_service, report_excel, report_pdf, report_service
from app.services.errors import DomainError
from app.web import render

router = APIRouter()


def _definition_or_404(slug: str):
    definition = get_report(slug)
    if definition is None:
        raise HTTPException(status_code=404)
    return definition


def _parse(
    db: Session,
    definition,
    request: Request,
):
    return report_service.parse_filters(db, definition, request.query_params)


def _render_report(
    request: Request,
    definition,
    parsed,
    *,
    status_code: int = 200,
    result=None,
):
    return render(
        request,
        "reports/report.html",
        definition=definition,
        result=result,
        errors=parsed.errors,
        choices=parsed.choices,
        filters=definition.filters,
        raw_values=dict(request.query_params),
        export_query=request.url.query,
        today=today_sao_paulo(),
        status_code=status_code,
    )


@router.get("/relatorios")
def reports_home(request: Request, db: Session = Depends(get_db)):
    categories = reports_by_category()
    return render(
        request,
        "reports/index.html",
        categories=categories,
        total_reports=sum(len(items) for _, _, _, items in categories),
    )


@router.get("/relatorios/{slug}/pdf")
def report_pdf_download(
    request: Request, slug: str, db: Session = Depends(get_db)
):
    definition = _definition_or_404(slug)
    parsed = _parse(db, definition, request)
    if parsed.errors:
        return _render_report(request, definition, parsed, status_code=400)
    try:
        result = report_service.build_report(
            db, definition, parsed, limit=None
        )
    except DomainError as exc:
        parsed.errors["_form"] = exc.message
        return _render_report(request, definition, parsed, status_code=400)
    institution = institution_service.get_institution(db)
    content = report_pdf.build_report_pdf(result, institution)
    filename = f"relatorio-{definition.slug}-{today_sao_paulo().isoformat()}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/relatorios/{slug}/xlsx")
def report_excel_download(
    request: Request, slug: str, db: Session = Depends(get_db)
):
    definition = _definition_or_404(slug)
    parsed = _parse(db, definition, request)
    if parsed.errors:
        return _render_report(request, definition, parsed, status_code=400)
    try:
        result = report_service.build_report(
            db, definition, parsed, limit=None
        )
    except DomainError as exc:
        parsed.errors["_form"] = exc.message
        return _render_report(request, definition, parsed, status_code=400)
    content = report_excel.build_report_excel(result)
    filename = f"relatorio-{definition.slug}-{today_sao_paulo().isoformat()}.xlsx"
    return Response(
        content=content,
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/relatorios/{slug}")
def report_view(request: Request, slug: str, db: Session = Depends(get_db)):
    definition = _definition_or_404(slug)
    parsed = _parse(db, definition, request)
    if parsed.errors:
        return _render_report(request, definition, parsed, status_code=400)
    try:
        result = report_service.build_report(
            db, definition, parsed, limit=report_service.PREVIEW_LIMIT
        )
    except DomainError as exc:
        parsed.errors["_form"] = exc.message
        return _render_report(request, definition, parsed, status_code=400)
    return _render_report(request, definition, parsed, result=result)
