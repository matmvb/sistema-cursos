"""Diagnóstico do servidor — verifica banco, migrações, pastas e porta.

Uso:
    python scripts/diagnose.py
    python scripts/diagnose.py --port 8000

Não altera dados: apenas abre o banco em modo leitura/consulta e testa
permissões de escrita nas pastas de trabalho.
"""

from __future__ import annotations

import argparse
import platform
import shutil
import socket
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from alembic.script import ScriptDirectory  # noqa: E402
from sqlalchemy import inspect  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database.session import (  # noqa: E402
    alembic_config,
    current_revision,
    database_status,
    get_engine,
)
from app.services import backup_service  # noqa: E402

OK = "[ OK ]"
FAIL = "[FALHA]"
WARN = "[AVISO]"

results: list[tuple[str, str, str]] = []


def check(status: str, label: str, detail: str = "") -> None:
    results.append((status, label, detail))


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnóstico do Sistema de Gestão de Cursos")
    parser.add_argument("--port", type=int, default=None, help="porta a verificar (padrão: configurada)")
    args = parser.parse_args()

    settings = get_settings()
    port = args.port or settings.port

    version = sys.version_info
    check(
        OK if version >= (3, 12) else FAIL,
        "Python",
        f"{platform.python_version()} (mínimo 3.12)",
    )

    try:
        settings.ensure_directories()
        probe = settings.data_dir / ".diagnostico.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        check(OK, "Pasta de dados gravável", str(settings.data_dir))
    except OSError as exc:
        check(FAIL, "Pasta de dados", str(exc))

    db_path = settings.database_path
    if db_path.exists():
        check(OK, "Banco de dados encontrado", str(db_path))
    else:
        check(FAIL, "Banco de dados", "arquivo ainda não existe (execute o sistema uma vez)")

    try:
        status = database_status()
        if status.get("ok"):
            check(OK, "Conexão SQLite", f"SQLite {sqlite3.sqlite_version}")
        else:
            check(FAIL, "Conexão SQLite", str(status.get("error")))
    except Exception as exc:  # pragma: no cover
        check(FAIL, "Conexão SQLite", str(exc))

    try:
        engine = get_engine()
        with engine.connect() as connection:
            fk = connection.exec_driver_sql("PRAGMA foreign_keys").scalar()
            journal = connection.exec_driver_sql("PRAGMA journal_mode").scalar()
        check(OK if fk else FAIL, "Integridade referencial (foreign_keys)", str(fk))
        check(OK if str(journal).lower() == "wal" else WARN, "Modo WAL", str(journal))
    except Exception as exc:  # pragma: no cover
        check(FAIL, "Pragmas do SQLite", str(exc))

    try:
        revision = current_revision()
        head = ScriptDirectory.from_config(alembic_config()).get_current_head()
        check(
            OK if revision == head else FAIL,
            "Migrações",
            f"atual={revision or 'nenhuma'} · esperada={head}",
        )
    except Exception as exc:  # pragma: no cover
        check(FAIL, "Migrações", str(exc))

    try:
        tables = set(inspect(get_engine()).get_table_names())
        required = {"app_settings", "audit_log", "alembic_version"}
        missing = required - tables
        check(OK if not missing else FAIL, "Tabelas essenciais", ", ".join(sorted(tables)) or "nenhuma")
    except Exception as exc:  # pragma: no cover
        check(FAIL, "Tabelas essenciais", str(exc))

    if settings.secret_key_path.exists():
        size = settings.secret_key_path.stat().st_size
        check(OK if size >= 32 else WARN, "Chave de sessão", f"{size} bytes")
    else:
        check(WARN, "Chave de sessão", "será criada na primeira inicialização")

    try:
        settings.effective_backup_dir.mkdir(parents=True, exist_ok=True)
        probe = settings.effective_backup_dir / ".diagnostico.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        check(OK, "Pasta de backups gravável", str(settings.effective_backup_dir))
    except OSError as exc:
        check(FAIL, "Pasta de backups", str(exc))

    try:
        for label, directory in (
            ("Backups automáticos", settings.automatic_backup_dir),
            ("Backups manuais", settings.manual_backup_dir),
            ("Pasta temporária", settings.temp_dir),
        ):
            directory.mkdir(parents=True, exist_ok=True)
            probe = directory / ".diagnostico.tmp"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            check(OK, label, str(directory))
    except OSError as exc:
        check(FAIL, "Estrutura de backup", str(exc))

    try:
        records = backup_service.read_history(settings)
        if not records:
            check(WARN, "Histórico de backups", "nenhum backup registrado")
        else:
            last = records[0]
            status = last.get("status")
            check(
                OK if status == "valid" else WARN,
                "Último backup",
                f"{last.get('backup_type')} · {last.get('created_at')} · {status}",
            )
    except Exception as exc:  # pragma: no cover
        check(WARN, "Histórico de backups", str(exc))

    try:
        free = shutil.disk_usage(settings.data_dir).free
        check(
            OK if free >= 500 * 1024 * 1024 else WARN,
            "Espaço em disco",
            f"{free / (1024 ** 3):.1f} GB livres",
        )
    except OSError as exc:  # pragma: no cover
        check(WARN, "Espaço em disco", str(exc))

    check(
        OK if settings.host == "127.0.0.1" else FAIL,
        "Bind local",
        settings.host,
    )

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            check(OK, f"Porta {port}", "servidor respondendo em 127.0.0.1")
    except OSError:
        probe_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe_socket.bind(("127.0.0.1", port))
            check(OK, f"Porta {port}", "livre para uso local")
        except OSError as exc:
            check(WARN, f"Porta {port}", f"indisponível: {exc}")
        finally:
            probe_socket.close()

    check(OK, "Acesso local", f"http://127.0.0.1:{port}")

    print()
    print("=" * 68)
    print(" Diagnóstico — Sistema de Gestão de Cursos")
    print("=" * 68)
    for status, label, detail in results:
        print(f"{status} {label}")
        if detail:
            print(f"        {detail}")
    print("=" * 68)

    failures = sum(1 for status, _, _ in results if status == FAIL)
    warnings = sum(1 for status, _, _ in results if status == WARN)
    print(f"Resultado: {len(results)} verificações · {failures} falha(s) · {warnings} aviso(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
