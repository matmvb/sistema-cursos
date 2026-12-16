"""Schemas de aulas e frequência."""

from __future__ import annotations

from datetime import date, time
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.core.attendance import SESSION_HELD, SESSION_SCHEDULED
from app.schemas.common import clean_optional, parse_date, parse_optional_int, parse_time


class AttendanceSessionForm(BaseModel):
    model_config = ConfigDict(extra="ignore")

    class_id: int
    date: date
    start_time: time | None = None
    end_time: time | None = None
    description: str | None = None
    notes: str | None = None
    status: str = SESSION_SCHEDULED

    @field_validator("class_id", mode="before")
    @classmethod
    def _class_id(cls, value: Any) -> int:
        parsed = parse_optional_int(value, label="Turma", minimum=1, required=True)
        assert parsed is not None
        return parsed

    @field_validator("date", mode="before")
    @classmethod
    def _date(cls, value: Any) -> date:
        parsed = parse_date(value, label="Data da aula", required=True)
        assert parsed is not None
        return parsed

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def _time(cls, value: Any, info) -> time | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        label = "início" if info.field_name == "start_time" else "término"
        return parse_time(value, label=label)

    @field_validator("description", mode="before")
    @classmethod
    def _description(cls, value: Any) -> str | None:
        return clean_optional(value, "Conteúdo", 2000)

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, value: Any) -> str | None:
        return clean_optional(value, "Observações", 2000)

    @field_validator("status", mode="before")
    @classmethod
    def _status(cls, value: Any) -> str:
        normalized = str(value or SESSION_SCHEDULED).strip().lower()
        if normalized not in {SESSION_SCHEDULED, SESSION_HELD}:
            raise ValueError("Situação da aula inválida.")
        return normalized

    @model_validator(mode="after")
    def _validate_times(self) -> AttendanceSessionForm:
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError(
                "Informe os dois horários ou deixe ambos em branco."
            )
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("O horário de término deve ser posterior ao início.")
        return self
