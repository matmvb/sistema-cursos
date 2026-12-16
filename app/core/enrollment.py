"""Constantes e regras de situação de matrícula."""

from __future__ import annotations

STATUS_ACTIVE = "active"
STATUS_SUSPENDED = "suspended"
STATUS_CANCELLED = "cancelled"
STATUS_COMPLETED = "completed"

STATUSES = (STATUS_ACTIVE, STATUS_SUSPENDED, STATUS_CANCELLED, STATUS_COMPLETED)

STATUS_LABELS = {
    STATUS_ACTIVE: "Ativa",
    STATUS_SUSPENDED: "Suspensa",
    STATUS_CANCELLED: "Cancelada",
    STATUS_COMPLETED: "Concluída",
}

STATUS_TONES = {
    STATUS_ACTIVE: "success",
    STATUS_SUSPENDED: "warning",
    STATUS_CANCELLED: "danger",
    STATUS_COMPLETED: "info",
}

# Apenas matrícula ativa ocupa vaga.
OCCUPYING_STATUSES = {STATUS_ACTIVE}

# Bloqueiam duplicidade, inativação de aluno/turma e alterações estruturais.
BLOCKING_STATUSES = {STATUS_ACTIVE, STATUS_SUSPENDED}

ALLOWED_TRANSITIONS = {
    STATUS_ACTIVE: {STATUS_SUSPENDED, STATUS_CANCELLED, STATUS_COMPLETED},
    STATUS_SUSPENDED: {STATUS_ACTIVE, STATUS_CANCELLED},
    STATUS_COMPLETED: set(),
    STATUS_CANCELLED: set(),
}

# Situações terminais não aceitam edição de dados.
TERMINAL_STATUSES = {STATUS_CANCELLED, STATUS_COMPLETED}

# Justificativa obrigatória nestas mudanças.
JUSTIFICATION_REQUIRED_FOR = {STATUS_SUSPENDED, STATUS_CANCELLED}

DISCOUNT_FIXED = "fixed"
DISCOUNT_PERCENT = "percent"

DISCOUNT_TYPES = (DISCOUNT_FIXED, DISCOUNT_PERCENT)
DISCOUNT_LABELS = {
    DISCOUNT_FIXED: "Valor fixo (R$)",
    DISCOUNT_PERCENT: "Percentual (%)",
}

HISTORY_SOURCE_LABELS = {
    "create": "Criação",
    "update": "Alteração de dados",
    "status": "Mudança de situação",
    "transfer": "Transferência de turma",
}


def allowed_transitions(status: str) -> set[str]:
    return ALLOWED_TRANSITIONS.get(status, set())


def can_transition(current: str, target: str) -> bool:
    return target in allowed_transitions(current)


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def source_label(source: str) -> str:
    return HISTORY_SOURCE_LABELS.get(source, source)
