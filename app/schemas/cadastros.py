"""Schemas de entrada dos cadastros (Pydantic v2)."""

from __future__ import annotations

from datetime import date, time
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import (
    clean_optional,
    normalize_cep,
    normalize_cpf,
    normalize_email,
    normalize_phone,
    normalize_state,
    parse_date,
    parse_int_list,
    parse_money_to_cents,
    parse_optional_int,
    parse_time,
    validate_birth_date,
    validate_name,
    weekdays_to_mask,
)

OPTIONAL_TEXT_LIMITS = {
    "rg": ("RG", 30),
    "street": ("Logradouro", 150),
    "number": ("Número", 20),
    "complement": ("Complemento", 80),
    "district": ("Bairro", 80),
    "city": ("Cidade", 100),
    "notes": ("Observações", 2000),
}

STUDENT_TEXT_LIMITS = {
    key: value for key, value in OPTIONAL_TEXT_LIMITS.items() if key != "rg"
}


class _BaseForm(BaseModel):
    model_config = ConfigDict(extra="ignore")


class GuardianForm(_BaseForm):
    name: str
    cpf: str | None = None
    rg: str | None = None
    birth_date: date | None = None
    phone_primary: str
    phone_secondary: str | None = None
    whatsapp: str | None = None
    email: str | None = None
    cep: str | None = None
    street: str | None = None
    number: str | None = None
    complement: str | None = None
    district: str | None = None
    city: str | None = None
    state: str | None = None
    notes: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, value: Any) -> str:
        return validate_name(value)

    @field_validator(*OPTIONAL_TEXT_LIMITS, mode="before")
    @classmethod
    def _optional_text(cls, value: Any, info) -> str | None:
        label, limit = OPTIONAL_TEXT_LIMITS[info.field_name]
        return clean_optional(value, label, limit)

    @field_validator("cpf", mode="before")
    @classmethod
    def _cpf(cls, value: Any) -> str | None:
        return normalize_cpf(value)

    @field_validator("birth_date", mode="before")
    @classmethod
    def _birth(cls, value: Any) -> date | None:
        return validate_birth_date(value)

    @field_validator("phone_primary", mode="before")
    @classmethod
    def _primary_phone(cls, value: Any) -> str:
        result = normalize_phone(value, label="Telefone principal")
        if result is None:
            raise ValueError("Informe o telefone principal.")
        return result

    @field_validator("phone_secondary", mode="before")
    @classmethod
    def _secondary_phone(cls, value: Any) -> str | None:
        return normalize_phone(value, label="Telefone secundário")

    @field_validator("whatsapp", mode="before")
    @classmethod
    def _whatsapp(cls, value: Any) -> str | None:
        return normalize_phone(value, label="WhatsApp")

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, value: Any) -> str | None:
        return normalize_email(value)

    @field_validator("cep", mode="before")
    @classmethod
    def _cep(cls, value: Any) -> str | None:
        return normalize_cep(value)

    @field_validator("state", mode="before")
    @classmethod
    def _state(cls, value: Any) -> str | None:
        return normalize_state(value)


class StudentForm(_BaseForm):
    name: str
    cpf: str | None = None
    birth_date: date
    phone: str | None = None
    email: str | None = None
    cep: str | None = None
    street: str | None = None
    number: str | None = None
    complement: str | None = None
    district: str | None = None
    city: str | None = None
    state: str | None = None
    notes: str | None = None
    guardian_ids: list[int] = Field(default_factory=list)
    financial_guardian_id: int | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, value: Any) -> str:
        return validate_name(value)

    @field_validator(*STUDENT_TEXT_LIMITS, mode="before")
    @classmethod
    def _optional_text(cls, value: Any, info) -> str | None:
        label, limit = STUDENT_TEXT_LIMITS[info.field_name]
        return clean_optional(value, label, limit)

    @field_validator("cpf", mode="before")
    @classmethod
    def _cpf(cls, value: Any) -> str | None:
        return normalize_cpf(value)

    @field_validator("birth_date", mode="before")
    @classmethod
    def _birth(cls, value: Any) -> date:
        parsed = validate_birth_date(value)
        if parsed is None:
            raise ValueError("Informe a data de nascimento.")
        return parsed

    @field_validator("phone", mode="before")
    @classmethod
    def _phone(cls, value: Any) -> str | None:
        return normalize_phone(value)

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, value: Any) -> str | None:
        return normalize_email(value)

    @field_validator("cep", mode="before")
    @classmethod
    def _cep(cls, value: Any) -> str | None:
        return normalize_cep(value)

    @field_validator("state", mode="before")
    @classmethod
    def _state(cls, value: Any) -> str | None:
        return normalize_state(value)

    @field_validator("guardian_ids", mode="before")
    @classmethod
    def _guardians(cls, value: Any) -> list[int]:
        return parse_int_list(value, label="Responsável")

    @field_validator("financial_guardian_id", mode="before")
    @classmethod
    def _financial(cls, value: Any) -> int | None:
        return parse_optional_int(
            value, label="Responsável financeiro", minimum=1
        )

    @model_validator(mode="after")
    def _validate_guardians(self) -> StudentForm:
        if not self.guardian_ids:
            raise ValueError("Selecione pelo menos um responsável.")
        if self.financial_guardian_id is None:
            raise ValueError("Indique o responsável financeiro.")
        if self.financial_guardian_id not in self.guardian_ids:
            raise ValueError(
                "O responsável financeiro deve estar entre os responsáveis selecionados."
            )
        return self


class TeacherForm(_BaseForm):
    name: str
    phone: str | None = None
    email: str | None = None
    notes: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, value: Any) -> str:
        return validate_name(value)

    @field_validator("phone", mode="before")
    @classmethod
    def _phone(cls, value: Any) -> str | None:
        return normalize_phone(value)

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, value: Any) -> str | None:
        return normalize_email(value)

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, value: Any) -> str | None:
        return clean_optional(value, "Observações", 2000)


class CourseForm(_BaseForm):
    name: str
    description: str | None = None
    workload_hours: int | None = None
    duration_months: int | None = None
    default_price_cents: int = 0

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("Informe o nome do curso.")
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("Informe o nome do curso.")
        if len(value) > 120:
            raise ValueError("O nome do curso deve ter no máximo 120 caracteres.")
        return value

    @field_validator("description", mode="before")
    @classmethod
    def _description(cls, value: Any) -> str | None:
        return clean_optional(value, "Descrição", 2000)

    @field_validator("workload_hours", mode="before")
    @classmethod
    def _workload(cls, value: Any) -> int | None:
        return parse_optional_int(
            value, label="Carga horária", minimum=0, maximum=10000
        )

    @field_validator("duration_months", mode="before")
    @classmethod
    def _duration(cls, value: Any) -> int | None:
        return parse_optional_int(
            value, label="Duração em meses", minimum=0, maximum=600
        )

    @field_validator("default_price_cents", mode="before")
    @classmethod
    def _price(cls, value: Any) -> int:
        return parse_money_to_cents(value, label="Valor de referência")


class ClassForm(_BaseForm):
    name: str
    course_id: int
    teacher_id: int | None = None
    weekdays: list[int] = Field(default_factory=list)
    start_time: time
    end_time: time
    start_date: date | None = None
    end_date: date | None = None
    capacity: int
    notes: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, value: Any) -> str:
        return validate_name(value, label="Identificação da turma", min_length=2)

    @field_validator("course_id", mode="before")
    @classmethod
    def _course(cls, value: Any) -> int:
        parsed = parse_optional_int(
            value, label="Curso", minimum=1, required=True
        )
        assert parsed is not None
        return parsed

    @field_validator("teacher_id", mode="before")
    @classmethod
    def _teacher(cls, value: Any) -> int | None:
        return parse_optional_int(value, label="Professor", minimum=1)

    @field_validator("weekdays", mode="before")
    @classmethod
    def _weekdays(cls, value: Any) -> list[int]:
        parsed = parse_int_list(value, label="Dia da semana")
        weekdays_to_mask(parsed)  # valida faixa e exige ao menos um
        return parsed

    @field_validator("start_time", mode="before")
    @classmethod
    def _start_time(cls, value: Any) -> time:
        return parse_time(value, label="início")

    @field_validator("end_time", mode="before")
    @classmethod
    def _end_time(cls, value: Any) -> time:
        return parse_time(value, label="término")

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def _dates(cls, value: Any) -> date | None:
        return parse_date(value, label="Data")

    @field_validator("capacity", mode="before")
    @classmethod
    def _capacity(cls, value: Any) -> int:
        parsed = parse_optional_int(
            value, label="Capacidade", minimum=1, maximum=5000, required=True
        )
        assert parsed is not None
        return parsed

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, value: Any) -> str | None:
        return clean_optional(value, "Observações", 2000)

    @model_validator(mode="after")
    def _validate_ranges(self) -> ClassForm:
        if self.end_time <= self.start_time:
            raise ValueError("O horário de término deve ser posterior ao de início.")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("A data de término não pode ser anterior à de início.")
        return self
