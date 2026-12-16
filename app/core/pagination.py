"""Paginação reutilizável para as listagens administrativas."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import ceil
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

PER_PAGE = 15


@dataclass(frozen=True)
class Page:
    items: list[Any]
    total: int
    page: int
    per_page: int
    pages: int

    @property
    def has_previous(self) -> bool:
        return self.page > 1

    @property
    def has_next(self) -> bool:
        return self.page < self.pages

    @property
    def first_item(self) -> int:
        return 0 if not self.total else (self.page - 1) * self.per_page + 1

    @property
    def last_item(self) -> int:
        return min(self.page * self.per_page, self.total)


def normalize_page(value: int | str | None) -> int:
    try:
        number = int(value) if value is not None else 1
    except (TypeError, ValueError):
        return 1
    return max(1, number)


def paginate(
    db: Session,
    model: type[Any],
    conditions: Sequence[Any],
    order_by: Sequence[Any],
    page: int | str | None,
    per_page: int = PER_PAGE,
    options: Sequence[Any] = (),
) -> Page:
    total = int(db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0)
    pages = max(1, ceil(total / per_page))
    current = min(normalize_page(page), pages)

    statement = select(model).where(*conditions)
    if options:
        statement = statement.options(*options)
    statement = statement.order_by(*order_by)
    statement = statement.offset((current - 1) * per_page).limit(per_page)
    items = list(db.scalars(statement))

    return Page(
        items=items,
        total=total,
        page=current,
        per_page=per_page,
        pages=pages,
    )
