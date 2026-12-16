"""Testes do endpoint de saúde, cabeçalhos e arquivos estáticos."""

from __future__ import annotations


def test_healthz_returns_ok_and_schema(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"]["ok"] is True
    assert payload["database"]["schema_revision"] == "0005_attendance"
    assert payload["version"] == "0.1.0"


def test_security_headers_present(client):
    response = client.get("/healthz")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"


def test_static_css_is_served(client):
    response = client.get("/static/css/app.css")
    assert response.status_code == 200
    assert "text/css" in response.headers["content-type"]
    assert ".app-shell" in response.text


def test_static_missing_returns_404(client):
    response = client.get("/static/nao-existe.css")
    assert response.status_code == 404
