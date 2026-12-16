"""Utilitários de segurança para CSRF e sessão local."""

from __future__ import annotations

import hmac
import os
import secrets
from pathlib import Path


def generate_token(nbytes: int = 24) -> str:
    """Gera um token opaco usado na proteção CSRF."""
    return secrets.token_urlsafe(nbytes)


def safe_compare(value: str | None, expected: str | None) -> bool:
    """Comparação em tempo constante tolerante a valores vazios."""
    if not value or not expected:
        return False
    return hmac.compare_digest(value.encode("utf-8"), expected.encode("utf-8"))


def load_or_create_secret_key(path: Path) -> str:
    """Carrega a chave de assinatura de sessão ou cria uma nova (0600)."""
    if path.exists():
        key = path.read_text(encoding="utf-8").strip()
        if key:
            return key
    key = secrets.token_urlsafe(48)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:  # Windows sem suporte completo a chmod
        pass
    return key
