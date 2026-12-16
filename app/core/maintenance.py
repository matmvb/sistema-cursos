"""Estado de manutenção e coordenação de operações críticas.

O estado é compartilhado pelo processo do servidor. Durante uma restauração,
novas requisições recebem 503 e operações de backup são bloqueadas.
"""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from app.core.finance import SAO_PAULO

_LOCK = threading.RLock()
_STATE: dict[str, Any] = {
    "active": False,
    "reason": "",
    "started_at": None,
}

# Garante que duas restaurações não ocorram ao mesmo tempo.
restore_lock = threading.Lock()


def activate(reason: str) -> None:
    with _LOCK:
        if not _STATE["active"]:
            _STATE["active"] = True
            _STATE["reason"] = reason
            _STATE["started_at"] = datetime.now(SAO_PAULO)


def deactivate() -> None:
    with _LOCK:
        _STATE["active"] = False
        _STATE["reason"] = ""
        _STATE["started_at"] = None


def is_active() -> bool:
    with _LOCK:
        return bool(_STATE["active"])


def snapshot() -> dict[str, Any]:
    with _LOCK:
        return dict(_STATE)
