"""Testes da arquitetura local: sem login, loopback e CSRF preservado."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from tests.helpers import extract_meta_csrf


def test_dashboard_opens_directly(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Painel" in response.text
    assert "Administrador" not in response.text


def test_authentication_routes_do_not_exist(client):
    for path in ("/login", "/setup"):
        assert client.get(path, follow_redirects=False).status_code == 404
    assert client.post("/logout", data={}, follow_redirects=False).status_code in (
        404,
        405,
    )


def test_no_admin_guard_on_core_pages(client):
    for path in (
        "/",
        "/alunos",
        "/responsaveis",
        "/professores",
        "/cursos",
        "/turmas",
        "/matriculas",
        "/financeiro",
        "/frequencia",
        "/relatorios",
        "/backup",
        "/servidor",
    ):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 200, path


def test_host_is_fixed_to_loopback(monkeypatch):
    from app.core.config import get_settings as settings_factory

    monkeypatch.setenv("SC_HOST", "0.0.0.0")
    settings_factory.cache_clear()
    try:
        with pytest.raises(ValidationError):
            Settings()
    finally:
        settings_factory.cache_clear()
    monkeypatch.delenv("SC_HOST", raising=False)
    settings_factory.cache_clear()
    try:
        assert get_settings().host == "127.0.0.1"
    finally:
        settings_factory.cache_clear()


def test_default_port_is_8000(monkeypatch):
    monkeypatch.delenv("SC_PORT", raising=False)
    get_settings.cache_clear()
    try:
        assert get_settings().port == 8000
    finally:
        get_settings.cache_clear()


def test_session_cookie_is_hardened(client):
    response = client.get("/")
    cookie = response.headers.get("set-cookie", "").lower()
    assert cookie.startswith("sc_session=")
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie


def test_csrf_is_still_required_for_post(client):
    response = client.post(
        "/responsaveis/novo",
        data={"name": "Sem Token", "phone_primary": "(11) 98888-7777"},
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert "Sessão expirada" in response.text


def test_csrf_and_flash_session_work(client):
    page = client.get("/")
    token = extract_meta_csrf(page.text)
    response = client.post(
        "/responsaveis/novo",
        data={
            "csrf_token": token,
            "name": "Responsável Local",
            "phone_primary": "(11) 98888-7777",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "Responsável Local" in response.text


def test_healthz_works_locally(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
