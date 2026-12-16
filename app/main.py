"""Aplicação FastAPI do Sistema de Gestão de Cursos."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import app_root, get_settings
from app.core.logging_config import configure_logging
from app.core.maintenance import is_active as maintenance_is_active
from app.core.security import load_or_create_secret_key
from app.database.session import reset_engine, run_migrations
from app.routers import (
    attendance,
    backup,
    classes,
    courses,
    dashboard,
    enrollments,
    finance,
    guardians,
    health,
    reports,
    server_info,
    students,
    teachers,
)
from app.services.backup_scheduler import start_scheduler, stop_scheduler
from app.web import render

logger = logging.getLogger(__name__)

STATUS_MESSAGES = {
    400: ("Requisição inválida", "Os dados enviados não puderam ser processados."),
    401: ("Não autorizado", "A operação não foi autorizada."),
    403: ("Acesso negado", "A operação não é permitida neste sistema."),
    404: ("Página não encontrada", "O endereço informado não existe ou foi movido."),
    405: ("Método não permitido", "A operação solicitada não é permitida nesta página."),
    429: ("Muitas requisições", "Aguarde alguns instantes antes de tentar novamente."),
    500: ("Erro interno", "Ocorreu um erro inesperado. Consulte os logs do servidor."),
}


def _security_headers_middleware(app: FastAPI):
    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; font-src 'self'; connect-src 'self'; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'self'",
        )
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), camera=(), microphone=()"
        )
        if not request.url.path.startswith("/static/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    return app


MAINTENANCE_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Sistema em manutenção</title>
  <link rel="stylesheet" href="/static/css/app.css">
</head>
<body class="maintenance-body">
  <main class="maintenance-card">
    <h1>Sistema em manutenção</h1>
    <p>Uma restauração de backup está em andamento. Aguarde alguns instantes e atualize a página.</p>
    <p class="muted">Operações de escrita estão temporariamente bloqueadas para proteger a integridade dos dados.</p>
  </main>
</body>
</html>"""


def _maintenance_middleware(app: FastAPI):
    @app.middleware("http")
    async def maintenance_guard(request: Request, call_next):
        if maintenance_is_active():
            path = request.url.path
            if not (path.startswith("/static/") or path == "/healthz"):
                return HTMLResponse(
                    MAINTENANCE_HTML,
                    status_code=503,
                    headers={
                        "Retry-After": "30",
                        "Cache-Control": "no-store",
                        "X-Content-Type-Options": "nosniff",
                        "X-Frame-Options": "DENY",
                    },
                )
        return await call_next(request)

    return app


def create_app() -> FastAPI:
    settings = get_settings()
    settings.ensure_directories()
    configure_logging(settings)
    secret_key = load_or_create_secret_key(settings.secret_key_path)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        run_migrations()
        start_scheduler(settings)

        local_url = f"http://127.0.0.1:{settings.port}"
        logger.info("%s %s iniciado em %s", settings.app_name, settings.version, local_url)

        try:
            yield
        finally:
            stop_scheduler()
            reset_engine()
            logger.info("Servidor encerrado")

    application = FastAPI(
        title=settings.app_name,
        version=settings.version,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )

    application.state.started_at = datetime.now(UTC)

    application.add_middleware(
        SessionMiddleware,
        secret_key=secret_key,
        session_cookie="sc_session",
        max_age=settings.session_max_age,
        same_site="lax",
        https_only=settings.cookie_secure,
    )
    _security_headers_middleware(application)
    _maintenance_middleware(application)

    static_dir = app_root() / "app" / "static"
    application.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    application.include_router(health.router)
    application.include_router(dashboard.router)
    application.include_router(server_info.router)
    application.include_router(guardians.router)
    application.include_router(students.router)
    application.include_router(teachers.router)
    application.include_router(courses.router)
    application.include_router(classes.router)
    application.include_router(enrollments.router)
    application.include_router(finance.router)
    application.include_router(attendance.router)
    application.include_router(reports.router)
    application.include_router(backup.router)

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        location = exc.headers.get("Location") if exc.headers else None
        if exc.status_code in (301, 302, 303, 307, 308) and location:
            return RedirectResponse(url=location, status_code=exc.status_code)

        if request.url.path.startswith("/healthz"):
            return JSONResponse(
                {"status": "error", "detail": exc.detail},
                status_code=exc.status_code,
            )

        if request.url.path.startswith("/static/"):
            return PlainTextResponse("Arquivo não encontrado.", status_code=exc.status_code)

        title, default_message = STATUS_MESSAGES.get(
            exc.status_code, ("Erro", "Não foi possível concluir a operação.")
        )
        message = default_message
        if exc.status_code not in STATUS_MESSAGES and isinstance(exc.detail, str) and exc.detail:
            message = exc.detail
        return render(
            request,
            "errors/error.html",
            status_code=exc.status_code,
            title=title,
            message=message,
            status_code_value=exc.status_code,
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        logger.debug("Falha de validação em %s: %s", request.url.path, exc.errors())
        return render(
            request,
            "errors/error.html",
            status_code=400,
            title="Dados inválidos",
            message="Verifique os campos do formulário e tente novamente.",
            status_code_value=400,
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error(
            "Erro não tratado em %s",
            request.url.path,
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        if request.url.path.startswith("/healthz"):
            return JSONResponse({"status": "error"}, status_code=500)
        return render(
            request,
            "errors/error.html",
            status_code=500,
            title="Erro interno",
            message="Ocorreu um erro inesperado. A equipe técnica deve consultar os logs do servidor.",
            status_code_value=500,
        )

    return application


app = create_app()
