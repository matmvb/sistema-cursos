"""Backup, validação, retenção, histórico e restauração do SQLite."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import sqlite3
import threading
import time
import uuid
from datetime import date, datetime, timedelta
from datetime import time as dt_time
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.core.finance import SAO_PAULO
from app.core.maintenance import (
    activate as activate_maintenance,
)
from app.core.maintenance import (
    deactivate as deactivate_maintenance,
)
from app.core.maintenance import (
    is_active as maintenance_active,
)
from app.core.maintenance import (
    restore_lock,
)
from app.database.base import Base
from app.database.session import (
    get_session_factory,
    head_revision,
    reset_engine,
    run_migrations,
)
from app.services import audit_service

logger = logging.getLogger(__name__)

BACKUP_TYPES = {
    "automatic": "Automático",
    "manual": "Manual",
    "safety": "Segurança",
}
BACKUP_DIRS = {
    "automatic": "automaticos",
    "manual": "manuais",
    "safety": "manuais",
}
VALID_STATUSES = {"valid", "invalid", "failed"}
HISTORY_LOCK = threading.RLock()
backup_lock = threading.RLock()


class BackupError(Exception):
    """Falha controlada em backup ou restauração."""


class BackupValidationError(BackupError):
    """Backup inválido, corrompido ou incompatível."""


def _now() -> datetime:
    return datetime.now(SAO_PAULO)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=SAO_PAULO)
    return parsed.astimezone(SAO_PAULO)


def _chmod(path: Path, mode: int = 0o600) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _replace_with_retry(source: Path, destination: Path) -> None:
    """No Windows, antivírus e handles abertos podem atrasar a substituição."""
    if os.name != "nt":
        os.replace(source, destination)
        return
    last_error: PermissionError | None = None
    for _ in range(12):
        try:
            os.replace(source, destination)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.4)
    assert last_error is not None
    raise last_error


def _remove_sqlite_sidecars(path: Path) -> None:
    """Remove arquivos auxiliares -wal/-shm deixados por conexões SQLite."""
    for suffix in ("-wal", "-shm"):
        sidecar = path.with_name(f"{path.name}{suffix}")
        try:
            sidecar.unlink()
        except FileNotFoundError:
            continue
        except OSError:
            logger.warning("Não foi possível remover %s", sidecar, exc_info=True)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temp.write_text(text, encoding="utf-8")
    _chmod(temp)
    _replace_with_retry(temp, path)
    _chmod(path)


def read_history(settings: Settings | None = None) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    path = settings.backup_history_path
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    with HISTORY_LOCK:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            logger.warning("Não foi possível ler o histórico de backups")
            return []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except (TypeError, ValueError):
            logger.warning("Linha inválida ignorada no histórico de backups")
            continue
        if isinstance(record, dict) and record.get("id"):
            records.append(record)
    records.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return records


def read_events(settings: Settings | None = None, limit: int = 30) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    path = settings.backup_events_path
    if not path.exists():
        return []
    with HISTORY_LOCK:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
    events: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        try:
            event = json.loads(line)
        except (TypeError, ValueError):
            continue
        if isinstance(event, dict):
            events.append(event)
    return list(reversed(events))


def _write_history(settings: Settings, records: list[dict[str, Any]]) -> None:
    body = "\n".join(json.dumps(record, ensure_ascii=False) for record in records)
    if body:
        body += "\n"
    _atomic_write(settings.backup_history_path, body)


def _append_record(settings: Settings, record: dict[str, Any]) -> None:
    with HISTORY_LOCK:
        records = read_history(settings)
        records.append(record)
        _write_history(settings, records)


def update_record(
    settings: Settings, record_id: str, **changes: Any
) -> dict[str, Any] | None:
    with HISTORY_LOCK:
        records = read_history(settings)
        updated = None
        for record in records:
            if record.get("id") == record_id:
                record.update(changes)
                updated = record
                break
        if updated is not None:
            _write_history(settings, records)
        return updated


def append_event(
    settings: Settings,
    event: str,
    result: str,
    detail: str = "",
    *,
    backup_id: str | None = None,
    actor: str = "local",
    ip_address: str | None = None,
) -> dict[str, Any]:
    payload = {
        "timestamp": _iso(_now()),
        "event": event,
        "result": result,
        "detail": detail,
        "backup_id": backup_id,
        "actor": actor,
        "ip_address": ip_address,
    }
    with HISTORY_LOCK:
        path = settings.backup_events_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
        _chmod(path)
    return payload


def _audit(action: str, details: dict[str, Any], ip_address: str | None) -> None:
    try:
        with get_session_factory()() as session:
            audit_service.record(
                session,
                action=action,
                entity="backup",
                details=details,
                ip_address=ip_address,
            )
    except Exception:  # pragma: no cover - auditoria não deve derrubar backup
        logger.warning("Não foi possível registrar auditoria de backup", exc_info=True)


def get_record(settings: Settings, record_id: str) -> dict[str, Any] | None:
    if not record_id or len(record_id) > 64:
        return None
    return next(
        (record for record in read_history(settings) if record.get("id") == record_id),
        None,
    )


def record_datetime(record: dict[str, Any]) -> datetime | None:
    return _parse_iso(record.get("created_at"))


def parse_timestamp(value: str | None) -> datetime | None:
    return _parse_iso(value)


def record_path(settings: Settings, record: dict[str, Any]) -> Path:
    filename = str(record.get("filename") or "")
    if not filename or Path(filename).is_absolute() or ".." in Path(filename).parts:
        raise BackupValidationError("Caminho de backup inválido.")
    root = settings.effective_backup_dir.resolve()
    path = (root / filename).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() != ".db":
        raise BackupValidationError("Caminho de backup inválido.")
    return path


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _required_tables() -> set[str]:
    import app.models  # noqa: F401  (registra todos os modelos no metadata)

    return set(Base.metadata.tables) | {"alembic_version"}


def validate_backup_file(
    path: Path, *, expected_revision: str | None = None
) -> dict[str, Any]:
    """Valida existência, hash, integridade, estrutura e revisão de um arquivo."""
    if not path.exists() or not path.is_file():
        raise BackupValidationError("Arquivo de backup não encontrado.")
    size = path.stat().st_size
    if size <= 0:
        raise BackupValidationError("Arquivo de backup vazio.")
    digest = _hash_file(path)
    try:
        connection = sqlite3.connect(
            f"file:{path.resolve().as_posix()}?mode=ro", uri=True, timeout=10
        )
    except sqlite3.Error as exc:
        raise BackupValidationError(f"Não foi possível abrir o backup: {exc}") from exc
    try:
        integrity_rows = connection.execute("PRAGMA integrity_check").fetchall()
        integrity = "ok" if integrity_rows == [("ok",)] else str(integrity_rows)
        if integrity != "ok":
            raise BackupValidationError("Falha na verificação de integridade do SQLite.")
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        if foreign_keys:
            raise BackupValidationError("O backup contém violações de chave estrangeira.")
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        missing = _required_tables() - tables
        if missing:
            raise BackupValidationError(
                "Estrutura incompatível: tabelas ausentes: "
                + ", ".join(sorted(missing))
            )
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        revision = row[0] if row else None
        expected = expected_revision or head_revision()
        if expected and revision != expected:
            raise BackupValidationError(
                f"Banco incompatível: revisão {revision or 'ausente'}, "
                f"esperada {expected}."
            )
    except sqlite3.Error as exc:
        raise BackupValidationError(f"Backup inválido: {exc}") from exc
    finally:
        connection.close()
        _remove_sqlite_sidecars(path)
    return {
        "size_bytes": size,
        "sha256": digest,
        "integrity_ok": True,
        "revision": revision,
    }


def _free_space_ok(target: Path, source_size: int, minimum: int) -> tuple[bool, int]:
    try:
        free = shutil.disk_usage(target).free
    except OSError:
        return True, 0
    required = max(minimum, source_size * 2 + 5 * 1024 * 1024)
    return free >= required, free


def create_backup(
    settings: Settings,
    backup_type: str,
    description: str = "",
    *,
    ip_address: str | None = None,
    allow_during_maintenance: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Gera um backup consistente via API SQLite e registra o resultado."""
    if backup_type not in BACKUP_TYPES:
        raise BackupError("Tipo de backup inválido.")
    if maintenance_active() and not allow_during_maintenance:
        raise BackupError("O sistema está em manutenção; backup bloqueado.")
    description = (description or "").strip()
    if len(description) > 200:
        raise BackupError("A descrição do backup deve ter no máximo 200 caracteres.")

    timestamp = now or _now()
    record_id = uuid.uuid4().hex
    dest_dir = (
        settings.automatic_backup_dir
        if backup_type == "automatic"
        else settings.manual_backup_dir
    )
    dest_dir.mkdir(parents=True, exist_ok=True)
    source_path = settings.database_path
    prefix = {
        "automatic": "automatico",
        "manual": "manual",
        "safety": "seguranca",
    }[backup_type]
    filename = f"{prefix}-{timestamp.strftime('%Y%m%d-%H%M%S')}-{record_id[:8]}.db"
    relative = f"{BACKUP_DIRS[backup_type]}/{filename}"
    final_path = dest_dir / filename
    temp_path = dest_dir / f".{filename}.tmp"
    started = time.monotonic()

    with backup_lock:
        recorded = False
        append_event(
            settings,
            "backup.started",
            "started",
            f"Backup {BACKUP_TYPES[backup_type].lower()} iniciado.",
            backup_id=record_id,
            ip_address=ip_address,
        )
        try:
            if not source_path.exists() or source_path.stat().st_size <= 0:
                raise BackupError("Banco de dados principal não encontrado ou vazio.")
            allowed, free = _free_space_ok(
                dest_dir, source_path.stat().st_size, settings.backup_min_free_bytes
            )
            if not allowed:
                raise BackupError(
                    "Espaço em disco insuficiente para gerar o backup."
                )
            if temp_path.exists():
                temp_path.unlink()
            source = sqlite3.connect(str(source_path), timeout=30)
            destination = sqlite3.connect(str(temp_path))
            try:
                source.execute("PRAGMA busy_timeout=10000")
                source.backup(destination)
            finally:
                destination.close()
                source.close()
            _remove_sqlite_sidecars(temp_path)
            if not temp_path.exists() or temp_path.stat().st_size <= 0:
                raise BackupError("O arquivo de backup não foi criado corretamente.")
            validation = validate_backup_file(temp_path)
            _chmod(temp_path)
            _replace_with_retry(temp_path, final_path)
            _remove_sqlite_sidecars(temp_path)
            _remove_sqlite_sidecars(final_path)
            _chmod(final_path)
            duration_ms = int((time.monotonic() - started) * 1000)
            record = {
                "id": record_id,
                "backup_type": backup_type,
                "created_at": _iso(timestamp),
                "description": description,
                "filename": relative,
                "size_bytes": validation["size_bytes"],
                "sha256": validation["sha256"],
                "integrity_ok": True,
                "revision": validation["revision"],
                "status": "valid",
                "error": None,
                "duration_ms": duration_ms,
                "verified_at": _iso(_now()),
                "deleted_at": None,
            }
            _append_record(settings, record)
            recorded = True
            append_event(
                settings,
                "backup.completed",
                "success",
                f"Backup {BACKUP_TYPES[backup_type].lower()} concluído.",
                backup_id=record_id,
                ip_address=ip_address,
            )
            _audit(
                "backup.create",
                {
                    "backup_id": record_id,
                    "type": backup_type,
                    "size_bytes": validation["size_bytes"],
                    "sha256": validation["sha256"],
                },
                ip_address,
            )
            try:
                apply_retention(settings, now=timestamp)
            except Exception:  # pragma: no cover - retenção não invalida o backup
                logger.warning("Falha na retenção de backups", exc_info=True)
            return record
        except Exception as exc:
            _remove_sqlite_sidecars(temp_path)
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
            _remove_sqlite_sidecars(final_path)
            if not recorded and final_path.exists():
                try:
                    final_path.unlink()
                except OSError:
                    pass
            duration_ms = int((time.monotonic() - started) * 1000)
            message = str(exc) or "Falha inesperada ao gerar backup."
            record = {
                "id": record_id,
                "backup_type": backup_type,
                "created_at": _iso(timestamp),
                "description": description,
                "filename": relative,
                "size_bytes": None,
                "sha256": None,
                "integrity_ok": False,
                "revision": None,
                "status": "failed",
                "error": message,
                "duration_ms": duration_ms,
                "verified_at": None,
                "deleted_at": None,
            }
            _append_record(settings, record)
            append_event(
                settings,
                "backup.failed",
                "failure",
                message,
                backup_id=record_id,
                ip_address=ip_address,
            )
            _audit(
                "backup.failed",
                {"backup_id": record_id, "type": backup_type, "error": message},
                ip_address,
            )
            logger.exception("Falha ao gerar backup %s", backup_type)
            raise BackupError(message) from exc


def verify_backup(
    settings: Settings, record_id: str, *, ip_address: str | None = None
) -> dict[str, Any]:
    record = get_record(settings, record_id)
    if record is None:
        raise BackupError("Backup não encontrado no histórico.")
    path = record_path(settings, record)
    now = _iso(_now())
    if not path.exists():
        update_record(
            settings,
            record_id,
            status="invalid",
            integrity_ok=False,
            error="Arquivo de backup não encontrado.",
            verified_at=now,
        )
        append_event(
            settings,
            "backup.verify",
            "failure",
            "Arquivo não encontrado.",
            backup_id=record_id,
            ip_address=ip_address,
        )
        raise BackupError("Arquivo de backup não encontrado.")
    try:
        validation = validate_backup_file(path)
        if record.get("sha256") and validation["sha256"] != record["sha256"]:
            raise BackupValidationError(
                "Hash SHA-256 divergente do registrado no histórico."
            )
    except Exception as exc:
        update_record(
            settings,
            record_id,
            status="invalid",
            integrity_ok=False,
            error=str(exc),
            verified_at=now,
        )
        append_event(
            settings,
            "backup.verify",
            "failure",
            str(exc),
            backup_id=record_id,
            ip_address=ip_address,
        )
        raise BackupError(str(exc)) from exc
    updated = update_record(
        settings,
        record_id,
        status="valid",
        integrity_ok=True,
        error=None,
        verified_at=now,
        size_bytes=validation["size_bytes"],
        sha256=validation["sha256"],
        revision=validation["revision"],
    )
    append_event(
        settings,
        "backup.verify",
        "success",
        "Integridade e hash validados.",
        backup_id=record_id,
        ip_address=ip_address,
    )
    _audit("backup.verify", {"backup_id": record_id}, ip_address)
    return updated or record


def scheduled_slot(settings: Settings, now: datetime | None = None) -> date:
    current = (now or _now()).astimezone(SAO_PAULO)
    cutoff = dt_time(hour=settings.backup_hour, minute=settings.backup_minute)
    return current.date() if current.time() >= cutoff else current.date() - timedelta(days=1)


def next_scheduled_run(settings: Settings, now: datetime | None = None) -> datetime:
    current = (now or _now()).astimezone(SAO_PAULO)
    candidate = current.replace(
        hour=settings.backup_hour,
        minute=settings.backup_minute,
        second=0,
        microsecond=0,
    )
    if candidate <= current:
        candidate += timedelta(days=1)
    return candidate


def latest_record(
    settings: Settings,
    *,
    backup_type: str | None = None,
    statuses: set[str] | None = None,
) -> dict[str, Any] | None:
    for record in read_history(settings):
        if backup_type and record.get("backup_type") != backup_type:
            continue
        if statuses and record.get("status") not in statuses:
            continue
        return record
    return None


def run_automatic_if_due(
    settings: Settings,
    now: datetime | None = None,
    *,
    ip_address: str | None = None,
) -> dict[str, Any] | None:
    """Executa o backup diário e recupera uma execução perdida na inicialização."""
    if maintenance_active():
        append_event(
            settings,
            "backup.auto_skipped",
            "skipped",
            "Sistema em manutenção.",
        )
        return None
    current = (now or _now()).astimezone(SAO_PAULO)
    slot = scheduled_slot(settings, current)
    last_success = latest_record(
        settings, backup_type="automatic", statuses={"valid"}
    )
    last_date = _parse_iso(last_success.get("created_at")) if last_success else None
    if last_date and last_date.date() >= slot:
        return None
    last_any = latest_record(settings, backup_type="automatic")
    last_attempt = _parse_iso(last_any.get("created_at")) if last_any else None
    if last_attempt and (current - last_attempt).total_seconds() < settings.backup_min_interval_seconds:
        return None
    catch_up = last_date is None or last_date.date() < slot
    description = "Backup automático diário"
    if catch_up:
        description = "Backup automático de recuperação (execução perdida)"
    try:
        return create_backup(
            settings,
            "automatic",
            description,
            ip_address=ip_address,
            now=current,
        )
    except BackupError:
        return None


def apply_retention(
    settings: Settings,
    *,
    retention_days: int | None = None,
    now: datetime | None = None,
) -> list[str]:
    """Remove backups automáticos antigos, preservando manuais e o último válido."""
    if maintenance_active():
        return []
    days = retention_days or settings.backup_retention_days
    current = (now or _now()).astimezone(SAO_PAULO)
    cutoff = current - timedelta(days=days)
    removed: list[str] = []
    with backup_lock:
        records = read_history(settings)
        available_valid = []
        for record in records:
            if record.get("status") != "valid":
                continue
            try:
                path = record_path(settings, record)
            except BackupValidationError:
                continue
            if path.exists():
                available_valid.append(record)
        for record in records:
            if record.get("backup_type") != "automatic":
                continue
            if record.get("status") != "valid":
                continue
            created = _parse_iso(record.get("created_at"))
            if created is None or created >= cutoff:
                continue
            if len(available_valid) <= 1:
                append_event(
                    settings,
                    "backup.retention_skipped",
                    "skipped",
                    "Retenção preservou o único backup válido.",
                    backup_id=record.get("id"),
                )
                continue
            try:
                path = record_path(settings, record)
            except BackupValidationError:
                continue
            if not path.exists():
                continue
            try:
                path.unlink()
            except OSError as exc:
                append_event(
                    settings,
                    "backup.retention_failed",
                    "failure",
                    f"Não foi possível remover backup: {exc}",
                    backup_id=record.get("id"),
                )
                continue
            available_valid = [
                item for item in available_valid if item.get("id") != record.get("id")
            ]
            removed.append(str(record.get("id")))
            update_record(
                settings,
                str(record.get("id")),
                deleted_at=_iso(current),
                error="Arquivo removido pela retenção.",
            )
            append_event(
                settings,
                "backup.retention",
                "success",
                "Backup automático removido pela retenção.",
                backup_id=record.get("id"),
            )
        if not removed:
            append_event(
                settings,
                "backup.retention",
                "success",
                f"Retenção verificada ({days} dias); nenhum arquivo removido.",
            )
    return removed


def _move_if_exists(source: Path, destination: Path) -> None:
    if source.exists():
        _replace_with_retry(source, destination)


def _remove_if_exists(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        logger.warning("Não foi possível remover arquivo temporário %s", path)


def restore_backup(
    settings: Settings,
    record_id: str,
    confirmation: str,
    *,
    ip_address: str | None = None,
) -> dict[str, Any]:
    """Restaura um backup validado com rollback automático em caso de falha."""
    if (confirmation or "").strip().upper() != "RESTAURAR":
        raise BackupError('Digite "RESTAURAR" para confirmar a substituição dos dados.')
    if not restore_lock.acquire(blocking=False):
        raise BackupError("Já existe uma restauração em andamento.")
    record = get_record(settings, record_id)
    if record is None:
        restore_lock.release()
        raise BackupError("Backup não encontrado no histórico.")
    try:
        selected = record_path(settings, record)
    except BackupValidationError as exc:
        restore_lock.release()
        raise BackupError(str(exc)) from exc
    old_db = settings.temp_dir / f"restore-old-{record_id}.db"
    old_wal = settings.temp_dir / f"restore-old-{record_id}.db-wal"
    old_shm = settings.temp_dir / f"restore-old-{record_id}.db-shm"
    new_db = settings.temp_dir / f"restore-new-{record_id}.db"
    maintenance_started = False
    old_moved = False
    new_installed = False
    try:
        append_event(
            settings,
            "restore.requested",
            "started",
            "Restauração solicitada.",
            backup_id=record_id,
            ip_address=ip_address,
        )
        if record.get("status") != "valid":
            raise BackupError("Somente um backup válido pode ser restaurado.")
        if not selected.exists():
            raise BackupError("Arquivo de backup não encontrado.")
        validation = validate_backup_file(selected)
        if validation["sha256"] != record.get("sha256"):
            raise BackupValidationError("Hash SHA-256 divergente do backup selecionado.")
        safety = create_backup(
            settings,
            "safety",
            "Backup de segurança automático antes da restauração",
            ip_address=ip_address,
        )
        if safety.get("status") != "valid":
            raise BackupError("Não foi possível criar o backup de segurança.")
        activate_maintenance("Restauração de backup em andamento")
        maintenance_started = True
        append_event(
            settings,
            "maintenance.enter",
            "started",
            "Sistema em manutenção para restauração.",
            backup_id=record_id,
            ip_address=ip_address,
        )
        _audit(
            "backup.restore_started",
            {"backup_id": record_id, "safety_backup_id": safety.get("id")},
            ip_address,
        )
        reset_engine()
        _move_if_exists(settings.database_path, old_db)
        old_moved = True
        _move_if_exists(Path(f"{settings.database_path}-wal"), old_wal)
        _move_if_exists(Path(f"{settings.database_path}-shm"), old_shm)
        shutil.copy2(selected, new_db)
        _chmod(new_db)
        copy_validation = validate_backup_file(new_db)
        if copy_validation["sha256"] != validation["sha256"]:
            raise BackupValidationError("A cópia de restauração não confere com o backup.")
        _replace_with_retry(new_db, settings.database_path)
        new_installed = True
        _chmod(settings.database_path, 0o600)
        reset_engine()
        run_migrations()
        final_validation = validate_backup_file(settings.database_path)
        if not final_validation["integrity_ok"]:
            raise BackupValidationError("O banco restaurado não passou na verificação final.")
        _remove_if_exists(old_db)
        _remove_if_exists(old_wal)
        _remove_if_exists(old_shm)
        deactivate_maintenance()
        maintenance_started = False
        append_event(
            settings,
            "restore.completed",
            "success",
            "Restauração concluída e validada.",
            backup_id=record_id,
            ip_address=ip_address,
        )
        _audit(
            "backup.restore_completed",
            {"backup_id": record_id, "safety_backup_id": safety.get("id")},
            ip_address,
        )
        return record
    except Exception as exc:
        logger.exception("Falha na restauração do backup %s", record_id)
        append_event(
            settings,
            "restore.failed",
            "failure",
            str(exc),
            backup_id=record_id,
            ip_address=ip_address,
        )
        rollback_ok = False
        if old_moved:
            try:
                reset_engine()
                _remove_if_exists(new_db)
                if new_installed:
                    _remove_if_exists(settings.database_path)
                    _remove_if_exists(Path(f"{settings.database_path}-wal"))
                    _remove_if_exists(Path(f"{settings.database_path}-shm"))
                _move_if_exists(old_db, settings.database_path)
                _move_if_exists(old_wal, Path(f"{settings.database_path}-wal"))
                _move_if_exists(old_shm, Path(f"{settings.database_path}-shm"))
                reset_engine()
                validate_backup_file(settings.database_path)
                rollback_ok = True
                deactivate_maintenance()
                maintenance_started = False
                append_event(
                    settings,
                    "restore.rollback",
                    "success",
                    "Banco anterior restaurado após falha.",
                    backup_id=record_id,
                    ip_address=ip_address,
                )
                _audit(
                    "backup.restore_rollback",
                    {"backup_id": record_id},
                    ip_address,
                )
            except Exception:
                logger.exception("Falha crítica no rollback da restauração")
                append_event(
                    settings,
                    "restore.rollback",
                    "failure",
                    "Falha crítica no rollback; sistema mantido em manutenção.",
                    backup_id=record_id,
                    ip_address=ip_address,
                )
                maintenance_started = True
        if rollback_ok or not old_moved:
            if maintenance_started:
                deactivate_maintenance()
            raise BackupError(
                f"A restauração falhou e o banco anterior foi preservado. {exc}"
            ) from exc
        raise BackupError(
            "A restauração falhou e o rollback automático não pôde ser concluído. "
            "O sistema permanece em manutenção; verifique os logs."
        ) from exc
    finally:
        _remove_if_exists(new_db)
        if not maintenance_started and old_moved:
            _remove_if_exists(old_db)
            _remove_if_exists(old_wal)
            _remove_if_exists(old_shm)
        restore_lock.release()


def backup_summary(settings: Settings, now: datetime | None = None) -> dict[str, Any]:
    records = read_history(settings)
    available: list[dict[str, Any]] = []
    total_size = 0
    for record in records:
        try:
            path = record_path(settings, record)
        except BackupValidationError:
            continue
        if path.exists():
            total_size += path.stat().st_size
            available.append(record)
    last_auto = next(
        (r for r in records if r.get("backup_type") == "automatic"), None
    )
    last_manual = next(
        (r for r in records if r.get("backup_type") in {"manual", "safety"}), None
    )
    next_run = next_scheduled_run(settings, now)
    try:
        free = shutil.disk_usage(settings.data_dir).free
    except OSError:
        free = 0
    warnings: list[str] = []
    if last_auto is None:
        warnings.append("Nenhum backup automático registrado ainda.")
    elif last_auto.get("status") != "valid":
        warnings.append("O último backup automático falhou ou está inválido.")
    if not available:
        warnings.append("Nenhum arquivo de backup disponível.")
    return {
        "records": records,
        "available": available,
        "total_size": total_size,
        "last_auto": last_auto,
        "last_manual": last_manual,
        "next_run": next_run,
        "free_space": free,
        "warnings": warnings,
        "retention_days": settings.backup_retention_days,
        "scheduler_enabled": settings.backup_scheduler_enabled,
        "events": read_events(settings, limit=20),
    }
