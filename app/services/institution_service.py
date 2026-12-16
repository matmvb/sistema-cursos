"""Dados da instituição usados nos recibos (configuração mínima)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AppSetting
from app.schemas.finance import InstitutionForm
from app.services import audit_service

INSTITUTION_KEYS = {
    "name": "institution.name",
    "document": "institution.document",
    "address": "institution.address",
    "phone": "institution.phone",
    "email": "institution.email",
}


def get_institution(db: Session) -> dict[str, str]:
    settings = get_settings()
    values: dict[str, str] = {"name": settings.app_name}
    for field, key in INSTITUTION_KEYS.items():
        if field == "name":
            continue
        record = db.get(AppSetting, key)
        values[field] = record.value if record and record.value else ""
    name_record = db.get(AppSetting, INSTITUTION_KEYS["name"])
    if name_record and name_record.value:
        values["name"] = name_record.value
    return values


def update_institution(
    db: Session, data: InstitutionForm, ip_address: str | None
) -> None:
    for field, key in INSTITUTION_KEYS.items():
        value = getattr(data, field)
        record = db.get(AppSetting, key)
        if record is None:
            record = AppSetting(key=key, value=value)
            db.add(record)
        else:
            record.value = value
    audit_service.record(
        db,
        action="institution.update",
        entity="institution",
        details={"fields": list(INSTITUTION_KEYS)},
        ip_address=ip_address,
        commit=False,
    )
    db.commit()


def institution_snapshot(db: Session) -> dict[str, str | None]:
    values: dict[str, Any] = get_institution(db)
    return {
        "institution_name": values["name"],
        "institution_document": values["document"] or None,
        "institution_address": values["address"] or None,
        "institution_phone": values["phone"] or None,
        "institution_email": values["email"] or None,
    }
