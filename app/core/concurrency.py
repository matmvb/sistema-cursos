"""Primitivas de concorrência compartilhadas pelo domínio.

O servidor roda em um único processo (um worker). O lock serializa operações
críticas de vaga no processo; o SQLite, por sua vez, serializa escritas com
`BEGIN IMMEDIATE`. Os dois mecanismos juntos evitam overbooking.
"""

from __future__ import annotations

import threading

capacity_lock = threading.RLock()
finance_lock = threading.RLock()
attendance_lock = threading.RLock()
