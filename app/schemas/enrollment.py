"""Schemas de matrícula, desconto, transferência e situação."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.core.enrollment import (
    DISCOUNT_FIXED,
    DISCOUNT_TYPES,
    JUSTIFICATION_REQUIRED_FOR,
    STATUS_LABELS,
    STATUSES,
)
from app.schemas.common import (
    clean_optional,
    parse_date,
    parse_money_to_cents,
    parse_optional_int,
    parse_percent_to_bp,
)


class _BaseForm(BaseModel):
    model_config = ConfigDict(extra="ignore")


def calculate_discount(
    contracted_value_cents: int, discount_type: str, discount_value: Any
) -> tuple[int, int | None]:
    """Retorna (desconto em centavos, percentual em basis points)."""
    if contracted_value_cents < 0:
        raise ValueError("O valor contratado não pode ser negativo.")
    if discount_type not in DISCOUNT_TYPES:
        raise ValueError("Tipo de desconto inválido.")

    if discount_type == DISCOUNT_FIXED:
        discount_cents = parse_money_to_cents(discount_value, label="Desconto")
        percent_bp = None
    else:
        percent_bp = parse_percent_to_bp(discount_value, label="Desconto")
        discount_cents = (contracted_value_cents * percent_bp + 5000) // 10000

    if discount_cents > contracted_value_cents:
        raise ValueError("O desconto não pode ser superior ao valor contratado.")
    return discount_cents, percent_bp


class EnrollmentFinancialForm(_BaseForm):
    start_date: date
    contracted_value_cents: int = 0
    discount_type: str = DISCOUNT_FIXED
    discount_value: str = "0"
    due_day: int
    notes: str | None = None

    discount_cents: int = 0
    discount_percent_bp: int | None = None
    final_value_cents: int = 0

    @field_validator("start_date", mode="before")
    @classmethod
    def _start_date(cls, value: Any) -> date:
        parsed = parse_date(value, label="Data de início", required=True)
        assert parsed is not None
        return parsed

    @field_validator("contracted_value_cents", mode="before")
    @classmethod
    def _contracted(cls, value: Any) -> int:
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError("Informe o valor contratado.")
        return parse_money_to_cents(value, label="Valor contratado")

    @field_validator("discount_type", mode="before")
    @classmethod
    def _discount_type(cls, value: Any) -> str:
        normalized = str(value or DISCOUNT_FIXED).strip().lower()
        if normalized not in DISCOUNT_TYPES:
            raise ValueError("Tipo de desconto inválido.")
        return normalized

    @field_validator("due_day", mode="before")
    @classmethod
    def _due_day(cls, value: Any) -> int:
        parsed = parse_optional_int(
            value, label="Dia de vencimento", minimum=1, maximum=31, required=True
        )
        assert parsed is not None
        return parsed

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, value: Any) -> str | None:
        return clean_optional(value, "Observações", 2000)

    @model_validator(mode="after")
    def _calculate(self) -> EnrollmentFinancialForm:
        discount_cents, percent_bp = calculate_discount(
            self.contracted_value_cents, self.discount_type, self.discount_value
        )
        self.discount_cents = discount_cents
        self.discount_percent_bp = percent_bp
        self.final_value_cents = self.contracted_value_cents - discount_cents
        if self.final_value_cents < 0:
            raise ValueError("O valor final não pode ser negativo.")
        return self


class EnrollmentForm(EnrollmentFinancialForm):
    student_id: int
    course_id: int
    class_id: int
    enrollment_date: date
    override_justification: str | None = None

    @field_validator("student_id", "course_id", "class_id", mode="before")
    @classmethod
    def _ids(cls, value: Any, info) -> int:
        labels = {
            "student_id": "Aluno",
            "course_id": "Curso",
            "class_id": "Turma",
        }
        parsed = parse_optional_int(
            value, label=labels[info.field_name], minimum=1, required=True
        )
        assert parsed is not None
        return parsed

    @field_validator("enrollment_date", mode="before")
    @classmethod
    def _enrollment_date(cls, value: Any) -> date:
        parsed = parse_date(value, label="Data da matrícula", required=True)
        assert parsed is not None
        return parsed

    @field_validator("override_justification", mode="before")
    @classmethod
    def _override(cls, value: Any) -> str | None:
        return clean_optional(value, "Justificativa de exceção", 2000)


class EnrollmentEditForm(EnrollmentFinancialForm):
    justification: str | None = None

    @field_validator("justification", mode="before")
    @classmethod
    def _justification(cls, value: Any) -> str | None:
        return clean_optional(value, "Motivo da alteração", 2000)


class TransferForm(_BaseForm):
    class_id: int
    transfer_date: date
    justification: str
    override_justification: str | None = None

    @field_validator("class_id", mode="before")
    @classmethod
    def _class_id(cls, value: Any) -> int:
        parsed = parse_optional_int(value, label="Turma", minimum=1, required=True)
        assert parsed is not None
        return parsed

    @field_validator("transfer_date", mode="before")
    @classmethod
    def _transfer_date(cls, value: Any) -> date:
        parsed = parse_date(value, label="Data da transferência", required=True)
        assert parsed is not None
        return parsed

    @field_validator("justification", mode="before")
    @classmethod
    def _justification(cls, value: Any) -> str:
        cleaned = clean_optional(value, "Justificativa", 2000)
        if not cleaned:
            raise ValueError("Informe a justificativa da transferência.")
        return cleaned

    @field_validator("override_justification", mode="before")
    @classmethod
    def _override(cls, value: Any) -> str | None:
        return clean_optional(value, "Justificativa de exceção", 2000)


class StatusChangeForm(_BaseForm):
    status: str
    justification: str | None = None

    @field_validator("status", mode="before")
    @classmethod
    def _status(cls, value: Any) -> str:
        normalized = str(value or "").strip().lower()
        if normalized not in STATUSES:
            raise ValueError("Situação inválida.")
        return normalized

    @field_validator("justification", mode="before")
    @classmethod
    def _justification(cls, value: Any) -> str | None:
        return clean_optional(value, "Justificativa", 2000)

    @model_validator(mode="after")
    def _require_justification(self) -> StatusChangeForm:
        if self.status in JUSTIFICATION_REQUIRED_FOR and not self.justification:
            raise ValueError(
                f"Informe a justificativa para alterar a matrícula para "
                f"{STATUS_LABELS[self.status]}."
            )
        return self

