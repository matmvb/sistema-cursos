"""Testes de backup, integridade, retenção, agendamento e restauração."""

from __future__ import annotations

import json
import sqlite3
import stat
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.core.maintenance import (
    activate,
    deactivate,
    is_active,
    restore_lock,
)
from app.database.session import get_session_factory
from app.models import AuditLog, Student
from app.services import backup_service
from tests.registry_helpers import create_guardian, create_student, created_id
from tests.report_helpers import make_context


def settings():
    return get_settings()


def make_backup(kind: str = "manual", description: str = "Teste", *, now=None):
    return backup_service.create_backup(
        settings(), kind, description, now=now
    )


def backup_rows():
    return backup_service.read_history(settings())


def backup_path(record) -> Path:
    return backup_service.record_path(settings(), record)


def test_manual_backup_records_hash_integrity_and_history(admin_client):
    response = admin_client.get("/backup")
    assert response.status_code == 200
    assert "Backup manual" in response.text
    assert "Histórico de backups" in response.text

    record = make_backup(description="Antes da atualização")
    assert record["status"] == "valid"
    assert record["backup_type"] == "manual"
    assert record["integrity_ok"] is True
    assert record["sha256"]
    assert len(record["sha256"]) == 64
    assert record["size_bytes"] > 0
    path = backup_path(record)
    assert path.exists()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert backup_service.validate_backup_file(path)["integrity_ok"] is True
    assert not path.with_name(path.name + "-wal").exists()
    assert not path.with_name(path.name + "-shm").exists()
    assert not [item for item in path.parent.iterdir() if item.name.startswith(f".{path.name}.")]

    page = admin_client.get("/backup")
    assert "Antes da atualização" in page.text
    assert "Válido" in page.text
    assert record["sha256"][:12] in page.text


def test_manual_backup_route_uses_csrf_and_records(admin_client):
    page = admin_client.get("/backup")
    import re

    token = re.search(r'name="csrf-token" content="([^"]+)"', page.text).group(1)
    response = admin_client.post(
        "/backup/manual",
        data={"csrf_token": token, "description": "Pela interface"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/backup"
    records = backup_rows()
    assert records[0]["description"] == "Pela interface"
    assert records[0]["status"] == "valid"


def test_wal_database_backup_contains_latest_committed_data(admin_client):
    with get_session_factory()() as session:
        student = Student(
            name="Aluno WAL Recente", birth_date=datetime(2012, 1, 1).date(), active=True
        )
        session.add(student)
        session.commit()
    record = make_backup(description="Depois do WAL")
    with sqlite3.connect(backup_path(record)) as connection:
        names = [row[0] for row in connection.execute("SELECT name FROM students")]
    assert "Aluno WAL Recente" in names


def test_verification_detects_corruption_hash_and_missing_file(admin_client):
    record = make_backup()
    path = backup_path(record)

    path.write_bytes(b"arquivo corrompido")
    with pytest.raises(backup_service.BackupError):
        backup_service.verify_backup(settings(), record["id"])
    updated = backup_service.get_record(settings(), record["id"])
    assert updated is not None
    assert updated["status"] == "invalid"
    assert updated["error"]

    record2 = make_backup(description="outro")
    path2 = backup_path(record2)
    path2.write_bytes(path2.read_bytes()[:-10])
    with pytest.raises(backup_service.BackupError):
        backup_service.verify_backup(settings(), record2["id"])

    record3 = make_backup(description="terceiro")
    backup_path(record3).unlink()
    with pytest.raises(backup_service.BackupError):
        backup_service.verify_backup(settings(), record3["id"])
    assert backup_service.get_record(settings(), record3["id"])["status"] == "invalid"


def test_incompatible_database_backup_is_rejected(admin_client):
    record = make_backup()
    path = backup_path(record)
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '0000_old'")
        connection.commit()
    with pytest.raises(backup_service.BackupValidationError):
        backup_service.validate_backup_file(path)


def test_restore_recovers_previous_data_and_preserves_history(admin_client):
    history_before = len(backup_rows())
    record = make_backup(description="Estado inicial")
    assert record["status"] == "valid"

    guardian_id = created_id(create_guardian(admin_client))
    created_id(
        create_student(
            admin_client,
            [guardian_id],
            name="Aluno Posterior",
            cpf="",
            email="posterior@example.com",
        )
    )
    with get_session_factory()() as session:
        assert session.query(Student).count() == 1

    page = admin_client.get(f"/backup/{record['id']}/restaurar")
    assert page.status_code == 200
    assert "substitui os dados atuais" in page.text
    import re

    token = re.search(r'name="csrf-token" content="([^"]+)"', page.text).group(1)
    response = admin_client.post(
        f"/backup/{record['id']}/restaurar",
        data={"csrf_token": token, "confirmation": "RESTAURAR"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/backup"
    with get_session_factory()() as session:
        assert session.query(Student).count() == 0
    rows = backup_rows()
    assert len(rows) >= history_before + 2  # backup inicial + segurança
    assert any(row["backup_type"] == "safety" for row in rows)
    assert any(event["event"] == "restore.completed" for event in backup_service.read_events(settings()))


def test_restore_requires_explicit_confirmation(admin_client):
    record = make_backup()
    with pytest.raises(backup_service.BackupError):
        backup_service.restore_backup(settings(), record["id"], "sim")
    with pytest.raises(backup_service.BackupError):
        backup_service.restore_backup(settings(), record["id"], "")


def test_restore_rejects_invalid_hash_and_keeps_current_database(admin_client):
    record = make_backup()
    path = backup_path(record)
    path.write_bytes(b"nao e um banco sqlite")
    with get_session_factory()() as session:
        session.add(
            Student(
                name="Aluno Antes da Falha",
                birth_date=datetime(2012, 1, 1).date(),
                active=True,
            )
        )
        session.commit()
    with pytest.raises(backup_service.BackupError):
        backup_service.restore_backup(settings(), record["id"], "RESTAURAR")
    with get_session_factory()() as session:
        assert session.query(Student).count() == 1
    assert not is_active()


def test_restore_rolls_back_when_post_restore_validation_fails(admin_client, monkeypatch):
    record = make_backup()
    with get_session_factory()() as session:
        session.add(
            Student(
                name="Aluno Que Deve Sobreviver",
                birth_date=datetime(2012, 1, 1).date(),
                active=True,
            )
        )
        session.commit()

    calls = {"count": 0}

    def fail_once():
        calls["count"] += 1
        raise RuntimeError("falha simulada após a substituição")

    monkeypatch.setattr(backup_service, "run_migrations", fail_once)
    with pytest.raises(backup_service.BackupError):
        backup_service.restore_backup(settings(), record["id"], "RESTAURAR")
    assert calls["count"] == 1
    assert not is_active()
    with get_session_factory()() as session:
        assert session.query(Student).count() == 1
        assert session.query(Student).one().name == "Aluno Que Deve Sobreviver"
    assert any(
        event["event"] == "restore.rollback" and event["result"] == "success"
        for event in backup_service.read_events(settings())
    )


def test_restore_lock_blocks_simultaneous_operation(admin_client):
    record = make_backup()
    assert restore_lock.acquire(blocking=False)
    try:
        with pytest.raises(backup_service.BackupError):
            backup_service.restore_backup(settings(), record["id"], "RESTAURAR")
    finally:
        restore_lock.release()


def test_backup_is_blocked_during_maintenance(admin_client):
    activate("teste de manutenção")
    try:
        assert is_active()
        with pytest.raises(backup_service.BackupError):
            make_backup()
    finally:
        deactivate()
    assert not is_active()


def test_maintenance_middleware_blocks_pages_but_allows_health_and_static(admin_client):
    activate("teste")
    try:
        response = admin_client.get("/", follow_redirects=False)
        assert response.status_code == 503
        assert "manutenção" in response.text.lower()
        assert admin_client.get("/healthz").status_code == 200
        assert admin_client.get("/static/css/app.css").status_code == 200
        response = admin_client.post("/backup/manual", data={})
        assert response.status_code == 503
    finally:
        deactivate()
    assert admin_client.get("/").status_code == 200


def test_retention_keeps_recent_manual_and_last_valid(admin_client, monkeypatch):
    now = datetime.now(backup_service.SAO_PAULO)
    original_retention = backup_service.apply_retention
    monkeypatch.setattr(backup_service, "apply_retention", lambda *args, **kwargs: [])
    old_auto = make_backup("automatic", "antigo", now=now - timedelta(days=45))
    recent_auto = make_backup("automatic", "recente", now=now - timedelta(days=2))
    old_manual = make_backup("manual", "manual antigo", now=now - timedelta(days=60))
    backup_service.update_record(
        settings(), old_auto["id"], created_at=(now - timedelta(days=45)).isoformat()
    )
    backup_service.update_record(
        settings(), old_manual["id"], created_at=(now - timedelta(days=60)).isoformat()
    )
    monkeypatch.setattr(backup_service, "apply_retention", original_retention)
    removed = backup_service.apply_retention(settings(), now=now)
    assert old_auto["id"] in removed
    assert not backup_path(old_auto).exists()
    assert backup_path(recent_auto).exists()
    assert backup_path(old_manual).exists()


def test_retention_never_removes_only_valid_backup(admin_client):
    now = datetime.now(backup_service.SAO_PAULO)
    record = make_backup("automatic", "único", now=now - timedelta(days=90))
    backup_service.update_record(
        settings(), record["id"], created_at=(now - timedelta(days=90)).isoformat()
    )
    removed = backup_service.apply_retention(settings(), now=now)
    assert removed == []
    assert backup_path(record).exists()


def test_scheduler_slot_and_next_run():
    now = datetime(2026, 12, 9, 9, 0, tzinfo=backup_service.SAO_PAULO)
    assert backup_service.scheduled_slot(settings(), now).isoformat() == "2026-12-08"
    later = now.replace(hour=23, minute=30)
    assert backup_service.scheduled_slot(settings(), later).isoformat() == "2026-12-09"
    next_run = backup_service.next_scheduled_run(settings(), now)
    assert next_run.date().isoformat() == "2026-12-09"
    assert next_run.hour == 23


def test_automatic_backup_and_catch_up(admin_client):
    now = datetime(2026, 12, 9, 9, 0, tzinfo=backup_service.SAO_PAULO)
    first = backup_service.run_automatic_if_due(settings(), now)
    assert first is not None
    assert first["backup_type"] == "automatic"
    assert backup_service.run_automatic_if_due(settings(), now) is None

    older = now - timedelta(days=2)
    backup_service.update_record(
        settings(), first["id"], created_at=older.isoformat()
    )
    catch_up = backup_service.run_automatic_if_due(settings(), now)
    assert catch_up is not None
    assert "recuperação" in catch_up["description"]


def test_backup_fails_cleanly_when_disk_space_is_insufficient(admin_client, monkeypatch):
    monkeypatch.setattr(
        backup_service.shutil,
        "disk_usage",
        lambda _path: type("Usage", (), {"free": 1})(),
    )
    with pytest.raises(backup_service.BackupError):
        make_backup(description="sem espaço")
    record = backup_rows()[0]
    assert record["status"] == "failed"
    assert "Espaço" in record["error"]


def test_backup_history_and_events_are_outside_database(admin_client):
    record = make_backup(description="persistente")
    assert settings().backup_history_path.exists()
    assert settings().backup_events_path.exists()
    payload = json.loads(settings().backup_history_path.read_text().splitlines()[0])
    assert payload["id"] == record["id"]
    assert "password" not in settings().backup_history_path.read_text().lower()
    events = backup_service.read_events(settings())
    assert any(event["event"] == "backup.completed" for event in events)


def test_no_public_backup_file_route(admin_client):
    record = make_backup()
    for path in (
        "/backup/history.jsonl",
        f"/backup/{record['id']}/arquivo",
        f"/backup/{record['id']}.db",
    ):
        response = admin_client.get(path, follow_redirects=False)
        assert response.status_code in (404, 405)


def test_backup_with_context_data_and_report_regression(admin_client):
    ctx = make_context(admin_client, "Z")
    record = make_backup(description="com dados")
    assert record["status"] == "valid"
    assert admin_client.get("/relatorios/alunos").status_code == 200
    assert admin_client.get("/financeiro").status_code == 200
    assert admin_client.get(f"/frequencia/turmas/{ctx['class_id']}").status_code == 200


def test_backup_records_audit_and_creates_directories(admin_client):
    record = make_backup(description="auditado")
    with get_session_factory()() as session:
        actions = {
            row.action
            for row in session.query(AuditLog)
            .filter(AuditLog.action.like("backup.%"))
            .all()
        }
    assert "backup.create" in actions
    assert settings().automatic_backup_dir.is_dir()
    assert settings().manual_backup_dir.is_dir()
    assert settings().temp_dir.is_dir()
    assert record["status"] == "valid"


def test_backup_excludes_uncommitted_transaction(admin_client):
    with get_session_factory()() as session:
        session.add(
            Student(
                name="Aluno Nao Confirmado",
                birth_date=datetime(2012, 1, 1).date(),
                active=True,
            )
        )
        session.flush()
        record = make_backup(description="com transação aberta")
        session.rollback()
    with sqlite3.connect(backup_path(record)) as connection:
        names = [row[0] for row in connection.execute("SELECT name FROM students")]
    assert "Aluno Nao Confirmado" not in names
    assert backup_service.validate_backup_file(backup_path(record))["integrity_ok"]


def test_restore_missing_or_incompatible_file_is_rejected(admin_client):
    record = make_backup(description="para falhar")
    backup_path(record).unlink()
    with pytest.raises(backup_service.BackupError):
        backup_service.restore_backup(settings(), record["id"], "RESTAURAR")
    assert not is_active()

    record2 = make_backup(description="incompatível")
    path = backup_path(record2)
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '0000_old'")
        connection.commit()
    with pytest.raises(backup_service.BackupError):
        backup_service.restore_backup(settings(), record2["id"], "RESTAURAR")
    assert not is_active()


def test_verify_and_restore_routes_require_csrf(admin_client):
    record = make_backup()
    for path, data in (
        (f"/backup/{record['id']}/verificar", {}),
        (f"/backup/{record['id']}/restaurar", {"confirmation": "RESTAURAR"}),
    ):
        response = admin_client.post(path, data=data, follow_redirects=False)
        assert response.status_code == 400
    assert admin_client.get("/backup").status_code == 200


def test_backup_settings_validation():
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError):
        Settings(backup_hour=25)
    with pytest.raises(ValidationError):
        Settings(backup_retention_days=0)
    valid = Settings(
        backup_hour=23,
        backup_minute=0,
        backup_retention_days=30,
        backup_scheduler_enabled=False,
    )
    assert valid.backup_hour == 23
    assert valid.backup_retention_days == 30


def test_only_one_scheduler_instance(monkeypatch):
    from app.services import backup_scheduler

    monkeypatch.setattr(
        backup_scheduler.BackupScheduler, "check_now", lambda self: None
    )
    current = settings().model_copy(update={"backup_scheduler_enabled": True})
    backup_scheduler.stop_scheduler()
    backup_scheduler.start_scheduler(current)
    first = backup_scheduler._scheduler
    assert first is not None
    backup_scheduler.start_scheduler(current)
    assert backup_scheduler._scheduler is first
    backup_scheduler.stop_scheduler()
    assert backup_scheduler._scheduler is None


def test_rollback_failure_keeps_maintenance_active(admin_client, monkeypatch):
    record = make_backup()
    with get_session_factory()() as session:
        session.add(
            Student(
                name="Aluno do Rollback Falho",
                birth_date=datetime(2012, 1, 1).date(),
                active=True,
            )
        )
        session.commit()

    original_validate = backup_service.validate_backup_file
    database_path = settings().database_path.resolve()

    def fail_after_swap():
        raise RuntimeError("falha simulada após a substituição")

    def fail_old_database(path, **kwargs):
        if Path(path).resolve() == database_path:
            raise backup_service.BackupValidationError("falha simulada no rollback")
        return original_validate(path, **kwargs)

    monkeypatch.setattr(backup_service, "run_migrations", fail_after_swap)
    monkeypatch.setattr(backup_service, "validate_backup_file", fail_old_database)
    try:
        with pytest.raises(backup_service.BackupError):
            backup_service.restore_backup(settings(), record["id"], "RESTAURAR")
        assert is_active()
        events = backup_service.read_events(settings())
        assert any(
            event["event"] == "restore.rollback" and event["result"] == "failure"
            for event in events
        )
    finally:
        deactivate()
    assert not is_active()


def test_backup_permission_failure_is_recorded(admin_client, monkeypatch):
    original_replace = backup_service.os.replace
    manual_dir = str(settings().manual_backup_dir)

    def deny_database_replace(source, destination):
        if str(destination).startswith(manual_dir) and str(destination).endswith(".db"):
            raise PermissionError("permissão negada")
        return original_replace(source, destination)

    monkeypatch.setattr(backup_service.os, "replace", deny_database_replace)
    with pytest.raises(backup_service.BackupError):
        make_backup(description="sem permissão")
    record = backup_rows()[0]
    assert record["status"] == "failed"
    assert "permissão" in record["error"].lower()
