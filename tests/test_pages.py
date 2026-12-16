"""Testes das páginas: painel, sistema local e página de erro."""

from __future__ import annotations

from tests.helpers import extract_meta_csrf


def test_dashboard_uses_real_data_and_links_modules(admin_client):
    response = admin_client.get("/")
    assert response.status_code == 200
    assert "Dados de demonstração" not in response.text
    assert response.text.count("kpi-card") == 4
    assert "Alunos cadastrados" in response.text
    assert "Recebido no mês" in response.text
    assert "Próximos vencimentos" in response.text
    for path in (
        "/alunos", "/responsaveis", "/professores", "/cursos", "/turmas",
        "/matriculas", "/financeiro", "/relatorios", "/backup",
    ):
        assert f'href="{path}"' in response.text


def test_dashboard_has_csrf_and_no_auth_controls(admin_client):
    response = admin_client.get("/")
    assert extract_meta_csrf(response.text)
    assert 'action="/logout"' not in response.text
    assert "Administrador" not in response.text
    assert "Rede local" not in response.text


def test_system_page_is_local_only(admin_client):
    response = admin_client.get("/servidor")
    assert response.status_code == 200
    assert "Sistema operacional" in response.text
    assert "Endereço local" in response.text
    assert "127.0.0.1:8000" in response.text
    assert "Pasta de dados" in response.text
    assert "firewall" not in response.text.lower()
    assert "rede local" not in response.text.lower()


def test_unknown_page_renders_error_screen(client):
    response = client.get("/pagina-inexistente")
    assert response.status_code == 404
    assert "Página não encontrada" in response.text
    assert "O endereço informado não existe" in response.text
    assert "Voltar ao painel" in response.text


def test_auth_routes_are_not_available(client):
    for path in ("/login", "/setup"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 404
    response = client.post("/logout", data={}, follow_redirects=False)
    assert response.status_code in (404, 405)
