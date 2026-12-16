"""Registro de auditoria de ações sensíveis."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def record(
    db: Session,
    *,
    action: str,
    entity: str,
    entity_id: str | None = None,
    actor: str = "local",
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    commit: bool = True,
) -> None:
    entry = AuditLog(
        actor=actor,
        action=action,
        entity=entity,
        entity_id=entity_id,
        details=json.dumps(details, ensure_ascii=False) if details else None,
        ip_address=ip_address,
    )
    db.add(entry)
    if commit:
        db.commit()
