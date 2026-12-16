"""Schemas do financeiro: pagamentos, estornos, recibos e instituição."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.finance import PAYMENT_METHODS, parse_competence
from app.schemas.common import (
    clean_optional,
    normalize_email,
    parse_date,
    parse_int_list,
    parse_money_to_cents,
)


class _BaseForm(BaseModel):
    model_config = ConfigDict(extra="ignore")


class PaymentForm(_BaseForm):
    amount_cents: int
    payment_date: date
    method: str
    notes: str | None = None

    @field_validator("amount_cents", mode="before")
    @classmethod
    def _amount(cls, value: Any) -> int:
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError("Informe o valor do pagamento.")
        amount = parse_money_to_cents(value, label="Valor do pagamento")
        if amount <= 0:
            raise ValueError("O valor do pagamento deve ser maior que zero.")
        return amount

    @field_validator("payment_date", mode="before")
    @classmethod
    def _date(cls, value: Any) -> date:
        parsed = parse_date(value, label="Data do pagamento", required=True)
        assert parsed is not None
        return parsed

    @field_validator("method", mode="before")
    @classmethod
    def _method(cls, value: Any) -> str:
        normalized = str(value or "").strip().lower()
        if normalized not in PAYMENT_METHODS:
            raise ValueError("Meio de pagamento inválido.")
        return normalized

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, value: Any) -> str | None:
        return clean_optional(value, "Observações", 2000)


class ReversalForm(_BaseForm):
    reason: str

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, value: Any) -> str:
        cleaned = clean_optional(value, "Motivo do estorno", 2000)
        if not cleaned:
            raise ValueError("Informe o motivo do estorno.")
        return cleaned


class ReceiptCancelForm(_BaseForm):
    reason: str

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, value: Any) -> str:
        cleaned = clean_optional(value, "Motivo do cancelamento", 2000)
        if not cleaned:
            raise ValueError("Informe o motivo do cancelamento do recibo.")
        return cleaned


class InstitutionForm(_BaseForm):
    name: str
    document: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Informe o nome da instituição.")
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("Informe o nome da instituição.")
        if len(cleaned) > 150:
            raise ValueError("O nome deve ter no máximo 150 caracteres.")
        return cleaned

    @field_validator("document", mode="before")
    @classmethod
    def _document(cls, value: Any) -> str | None:
        return clean_optional(value, "CNPJ", 30)

    @field_validator("address", mode="before")
    @classmethod
    def _address(cls, value: Any) -> str | None:
        return clean_optional(value, "Endereço", 250)

    @field_validator("phone", mode="before")
    @classmethod
    def _phone(cls, value: Any) -> str | None:
        return clean_optional(value, "Telefone", 30)

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, value: Any) -> str | None:
        return normalize_email(value)


class GenerationForm(_BaseForm):
    competence: str
    enrollment_ids: list[int] = Field(default_factory=list)

    @field_validator("competence", mode="before")
    @classmethod
    def _competence(cls, value: Any) -> str:
        try:
            year, month = parse_competence(str(value or ""))
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        return f"{year:04d}-{month:02d}"

    @field_validator("enrollment_ids", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> list[int]:
        return parse_int_list(value, label="Matrícula")

    @model_validator(mode="after")
    def _selection(self) -> GenerationForm:
        if not self.enrollment_ids:
            raise ValueError("Selecione pelo menos uma matrícula para a geração.")
        return self
