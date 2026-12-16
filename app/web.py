"""Camada web compartilhada: templates, mensagens flash e CSRF."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.templating import Jinja2Templates

from app.core.config import app_root, get_settings
from app.core.enrollment import status_label as enrollment_status_label
from app.core.finance import competence_label, payment_method_label
from app.core.formatting import (
    format_brl,
    format_bytes,
    format_cents_brl,
    format_date_br,
    format_datetime_br,
    format_percent_value,
)
from app.core.security import generate_token, safe_compare
from app.schemas.common import (
    format_cep,
    format_cpf,
    format_percent,
    format_phone,
    mask_to_labels,
)

CSRF_SESSION_KEY = "csrf_token"
FLASH_SESSION_KEY = "_flash"

templates = Jinja2Templates(directory=str(app_root() / "app" / "templates"))
templates.env.filters["brl"] = format_brl
templates.env.filters["cents"] = format_cents_brl
templates.env.filters["bytes"] = format_bytes
templates.env.filters["date_br"] = format_date_br
templates.env.filters["datetime_br"] = format_datetime_br
templates.env.filters["cpf"] = format_cpf
templates.env.filters["phone"] = format_phone
templates.env.filters["cep"] = format_cep
templates.env.filters["weekdays"] = mask_to_labels
templates.env.filters["percent"] = format_percent
templates.env.filters["percent_value"] = format_percent_value
templates.env.filters["payment_method"] = payment_method_label
templates.env.filters["competence"] = competence_label
templates.env.filters["enrollment_status"] = enrollment_status_label


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconhecido"


def ensure_csrf_token(request: Request) -> str:
    token = request.session.get(CSRF_SESSION_KEY)
    if not token:
        token = generate_token(18)
        request.session[CSRF_SESSION_KEY] = token
    return token


def csrf_is_valid(request: Request, token: str | None) -> bool:
    return safe_compare(token, request.session.get(CSRF_SESSION_KEY))


def flash(request: Request, message: str, category: str = "success") -> None:
    messages = request.session.setdefault(FLASH_SESSION_KEY, [])
    messages.append({"message": message, "category": category})


def pop_flash(request: Request) -> list[dict[str, str]]:
    return request.session.pop(FLASH_SESSION_KEY, [])


def render(
    request: Request,
    template_name: str,
    *,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
    **context: Any,
) -> HTMLResponse:
    settings = get_settings()
    payload: dict[str, Any] = {
        "app_name": settings.app_name,
        "version": settings.version,
        "csrf_token": ensure_csrf_token(request),
        "flash_messages": pop_flash(request),
        "current_path": request.url.path,
        "client_ip": client_ip(request),
    }
    payload.update(context)
    return templates.TemplateResponse(
        request,
        template_name,
        payload,
        status_code=status_code,
        headers=headers,
    )


def redirect(url: str, status_code: int = 303) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=status_code)


def csrf_error(request: Request) -> HTMLResponse:
    """Resposta padrão para formulário expirado ou sem token CSRF."""
    return render(
        request,
        "errors/error.html",
        status_code=400,
        title="Sessão expirada",
        message="O formulário expirou ou não pôde ser validado. Recarregue a página e tente novamente.",
        status_code_value=400,
    )
