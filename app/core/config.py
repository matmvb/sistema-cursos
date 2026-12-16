"""Configuração central da aplicação.

Todos os caminhos são resolvidos em tempo de execução a partir da pasta de
dados configurada. Nenhum caminho absoluto do computador de desenvolvimento
fica embutido no código.

Variáveis de ambiente (prefixo ``SC_``):
    SC_DATA_DIR      pasta de dados (banco, logs, backups, segredo de sessão)
    SC_BACKUP_DIR    pasta de backups (padrão: <data>/backups)
    SC_HOST          interface de escuta (fixa em 127.0.0.1)
    SC_PORT          porta HTTP (padrão 8000)
    SC_LOG_LEVEL     nível de log (padrão INFO)
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "Sistema de Gestão de Cursos"
APP_VERSION = "0.1.0"


def _default_data_dir() -> Path:
    """Resolve a pasta de dados sem depender do diretório de trabalho."""
    env_dir = os.environ.get("SC_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser()
    if getattr(sys, "frozen", False):  # executável PyInstaller
        program_data = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
        return Path(program_data) / "SistemaCursos"
    # Ambiente de desenvolvimento: <raiz do projeto>/data
    return Path(__file__).resolve().parents[2] / "data"


def app_root() -> Path:
    """Raiz dos recursos empacotados (templates, static, migrações)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SC_", extra="ignore")

    app_name: str = APP_NAME
    version: str = APP_VERSION

    host: str = "127.0.0.1"
    port: int = 8000

    data_dir: Path = Field(default_factory=_default_data_dir)
    backup_dir: Path | None = None
    database_filename: str = "sistema.db"

    log_level: str = "INFO"
    log_to_file: bool = True

    session_max_age: int = 8 * 60 * 60
    cookie_secure: bool = False

    backup_scheduler_enabled: bool = True
    backup_hour: int = Field(23, ge=0, le=23)
    backup_minute: int = Field(0, ge=0, le=59)
    backup_retention_days: int = Field(30, ge=1, le=3660)
    backup_check_interval_seconds: int = Field(60, ge=10, le=3600)
    backup_min_interval_seconds: int = Field(600, ge=0)
    backup_min_free_bytes: int = Field(50 * 1024 * 1024, ge=0)

    @field_validator("host")
    @classmethod
    def _loopback_only(cls, value: str) -> str:
        normalized = (value or "").strip()
        if normalized != "127.0.0.1":
            raise ValueError("A aplicação só pode escutar em 127.0.0.1.")
        return normalized

    @property
    def database_path(self) -> Path:
        return self.data_dir / self.database_filename

    @property
    def database_url(self) -> str:
        # as_posix() evita barras invertidas em URLs SQLite no Windows.
        return f"sqlite:///{self.database_path.as_posix()}"

    @property
    def effective_backup_dir(self) -> Path:
        return self.backup_dir or (self.data_dir / "backups")

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def temp_dir(self) -> Path:
        return self.data_dir / "temp"

    @property
    def automatic_backup_dir(self) -> Path:
        return self.effective_backup_dir / "automaticos"

    @property
    def manual_backup_dir(self) -> Path:
        return self.effective_backup_dir / "manuais"

    @property
    def backup_history_path(self) -> Path:
        return self.effective_backup_dir / "history.jsonl"

    @property
    def backup_events_path(self) -> Path:
        return self.effective_backup_dir / "events.jsonl"

    @property
    def config_path(self) -> Path:
        return self.data_dir / "config.json"

    @property
    def secret_key_path(self) -> Path:
        return self.data_dir / "secret.key"

    def ensure_directories(self) -> None:
        for directory in (
            self.data_dir,
            self.effective_backup_dir,
            self.automatic_backup_dir,
            self.manual_backup_dir,
            self.logs_dir,
            self.temp_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        for directory in (
            self.effective_backup_dir,
            self.automatic_backup_dir,
            self.manual_backup_dir,
            self.logs_dir,
            self.temp_dir,
        ):
            try:
                os.chmod(directory, 0o700)
            except OSError:
                pass


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Configuração única por processo (cacheada)."""
    return Settings()
