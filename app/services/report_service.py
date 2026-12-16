"""Consultas e indicadores dos relatórios administrativos, financeiros e acadêmicos.

Todas as funções são somente leitura. A classificação financeira e a frequência
reutilizam as regras centrais das etapas anteriores.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from datetime import time as dt_time
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.attendance import SESSION_HELD, attendance_percent
from app.core.enrollment import (
    HISTORY_SOURCE_LABELS,
    STATUS_LABELS,
    TERMINAL_STATUSES,
    source_label,
    status_label,
)
from app.core.finance import (
    INVOICE_STATUS_LABELS,
    PAYMENT_METHODS,
    SAO_PAULO,
    competence_label,
    parse_competence,
    today_sao_paulo,
)
from app.core.formatting import format_cents_brl, format_percent_value
from app.core.reports import ReportDefinition
from app.models import (
    AttendanceSession,
    Course,
    CourseClass,
    Enrollment,
    EnrollmentHistory,
    Guardian,
    Invoice,
    Payment,
    PaymentReversal,
    Receipt,
    Student,
    StudentGuardian,
    Teacher,
)
from app.schemas.common import format_cpf, format_phone, parse_date
from app.services import attendance_service, invoice_service
from app.services.errors import DomainError
from app.services.search import digits_contains as digits_condition
from app.services.search import text_contains as text_condition

PREVIEW_LIMIT = 200


@dataclass(frozen=True)
class Choice:
    value: str
    label: str


@dataclass(frozen=True)
class ReportColumn:
    key: str
    label: str
    kind: str = "text"  # text | date | datetime | money | int | percent
    weight: float = 1.0
    align: str = "left"


@dataclass
class ReportTable:
    title: str
    columns: list[ReportColumn]
    rows: list[dict[str, Any]]
    total_rows: int = 0
    totals: dict[str, Any] | None = None
    limited: bool = False


@dataclass
class ReportResult:
    definition: ReportDefinition
    tables: list[ReportTable]
    summary: list[dict[str, str]]
    filters_summary: list[str]
    generated_at: datetime
    choices: dict[str, list[Choice]] = field(default_factory=dict)


@dataclass
class ParsedReportFilters:
    values: dict[str, Any]
    errors: dict[str, str]
    choices: dict[str, list[Choice]]
    summary: list[str]


STATIC_CHOICES: dict[str, list[Choice]] = {
    "person_status": [
        Choice("all", "Todos"),
        Choice("active", "Ativos"),
        Choice("inactive", "Inativos"),
    ],
    "class_status": [
        Choice("all", "Todas"),
        Choice("active", "Ativas"),
        Choice("inactive", "Inativas"),
    ],
    "enrollment_status": [Choice("all", "Todas")]
    + [Choice(value, label) for value, label in STATUS_LABELS.items()],
    "invoice_status": [Choice("all", "Todas")]
    + [Choice(value, label) for value, label in INVOICE_STATUS_LABELS.items()],
    "history_source": [Choice("all", "Todos")]
    + [Choice(value, label) for value, label in HISTORY_SOURCE_LABELS.items()],
    "payment_method": [Choice("all", "Todos")]
    + [Choice(value, label) for value, label in PAYMENT_METHODS.items()],
}

DYNAMIC_KEYS = {"courses", "classes", "students"}
ID_KEYS = {"courses", "classes", "students"}


def _dynamic_choices(db: Session) -> dict[str, list[Choice]]:
    courses = list(
        db.scalars(select(Course).order_by(func.lower(Course.name), Course.id))
    )
    classes = list(
        db.scalars(
            select(CourseClass)
            .options(selectinload(CourseClass.course))
            .order_by(func.lower(CourseClass.name), CourseClass.id)
        )
    )
    students = list(
        db.scalars(select(Student).order_by(func.lower(Student.name), Student.id))
    )
    return {
        "courses": [
            Choice(str(item.id), f"{item.name}{'' if item.active else ' (inativo)'}")
            for item in courses
        ],
        "classes": [
            Choice(
                str(item.id),
                f"{item.name} — {item.course.name}"
                f"{'' if item.active else ' (inativa)'}",
            )
            for item in classes
        ],
        "students": [
            Choice(
                str(item.id), f"{item.name}{'' if item.active else ' (inativo)'}"
            )
            for item in students
        ],
    }


def build_choices(
    db: Session, definition: ReportDefinition
) -> dict[str, list[Choice]]:
    keys = {spec.choices for spec in definition.filters if spec.choices}
    dynamic: dict[str, list[Choice]] | None = None
    result: dict[str, list[Choice]] = {}
    for key in keys:
        if key in STATIC_CHOICES:
            result[key] = STATIC_CHOICES[key]
        elif key in DYNAMIC_KEYS:
            if dynamic is None:
                dynamic = _dynamic_choices(db)
            result[key] = dynamic[key]
    return result


def parse_filters(
    db: Session,
    definition: ReportDefinition,
    params: Mapping[str, str],
) -> ParsedReportFilters:
    choices = build_choices(db, definition)
    values: dict[str, Any] = {}
    errors: dict[str, str] = {}

    for spec in definition.filters:
        raw = (params.get(spec.name) or "").strip()
        if spec.kind == "text":
            if len(raw) > 150:
                errors[spec.name] = "A busca deve ter no máximo 150 caracteres."
                raw = raw[:150]
            values[spec.name] = raw
        elif spec.kind == "date":
            try:
                values[spec.name] = parse_date(raw, label=spec.label) if raw else None
            except ValueError as exc:
                errors[spec.name] = str(exc)
                values[spec.name] = None
        elif spec.kind == "competence":
            try:
                if raw:
                    year, month = parse_competence(raw)
                    values[spec.name] = f"{year:04d}-{month:02d}"
                else:
                    values[spec.name] = None
            except ValueError:
                errors[spec.name] = "Competência inválida. Use o formato MM/AAAA."
                values[spec.name] = None
        elif spec.kind == "select":
            available = {choice.value: choice for choice in choices.get(spec.choices or "", [])}
            if spec.required:
                if not raw:
                    errors[spec.name] = f"Selecione {spec.label.lower()}."
                    values[spec.name] = None
                    continue
            else:
                raw = raw or "all"
                if raw == "all":
                    values[spec.name] = None if spec.choices in ID_KEYS else "all"
                    continue
            if raw not in available:
                errors[spec.name] = "Selecione uma opção válida."
                values[spec.name] = None
                continue
            if spec.choices in ID_KEYS and raw != "all":
                values[spec.name] = int(raw)
            else:
                values[spec.name] = raw

    start = values.get("start")
    end = values.get("end")
    if start and end and start > end:
        errors.setdefault(
            "_form", "A data inicial não pode ser posterior à data final."
        )
    comp_start = values.get("competence_start")
    comp_end = values.get("competence_end")
    if comp_start and comp_end and comp_start > comp_end:
        errors.setdefault(
            "_form", "A competência inicial não pode ser posterior à final."
        )

    return ParsedReportFilters(
        values=values,
        errors=errors,
        choices=choices,
        summary=_filter_summary(definition, values, choices),
    )


def _filter_summary(
    definition: ReportDefinition,
    values: dict[str, Any],
    choices: dict[str, list[Choice]],
) -> list[str]:
    parts: list[str] = []
    for spec in definition.filters:
        value = values.get(spec.name)
        if value in (None, "", "all"):
            continue
        display: str
        if spec.kind == "date":
            display = value.strftime("%d/%m/%Y")
        elif spec.kind == "competence":
            display = competence_label(str(value))
        elif spec.kind == "select":
            lookup = {choice.value: choice.label for choice in choices.get(spec.choices or "", [])}
            display = lookup.get(str(value), str(value))
        else:
            display = str(value)
        parts.append(f"{spec.label}: {display}")
    return parts or ["Sem filtros adicionais."]


def _money(value: int) -> str:
    return format_cents_brl(int(value or 0))


def _percent(value: Decimal | None) -> str:
    return format_percent_value(value)


def _student_search(term: str) -> Any:
    searches = [
        text_condition(Student.name, term),
        text_condition(Student.email, term),
    ]
    for column in (Student.cpf, Student.phone):
        condition = digits_condition(column, term)
        if condition is not None:
            searches.append(condition)
    return Student.id.in_(select(Student.id).where(or_(*searches)))


def _guardian_search(term: str) -> Any:
    searches = [
        text_condition(Guardian.name, term),
        text_condition(Guardian.email, term),
    ]
    for column in (Guardian.cpf, Guardian.phone_primary, Guardian.whatsapp):
        condition = digits_condition(column, term)
        if condition is not None:
            searches.append(condition)
    return Guardian.id.in_(select(Guardian.id).where(or_(*searches)))


def _date_range(column: Any, start: date | None, end: date | None) -> list[Any]:
    conditions = []
    if start:
        conditions.append(column >= start)
    if end:
        conditions.append(column <= end)
    return conditions


def _competence_range(
    column: Any, start: str | None, end: str | None
) -> list[Any]:
    conditions = []
    if start:
        conditions.append(column >= start)
    if end:
        conditions.append(column <= end)
    return conditions


def _enrollment_filter_conditions(
    filters: dict[str, Any],
) -> list[Any]:
    conditions: list[Any] = []
    if filters.get("course_id"):
        conditions.append(Enrollment.course_id == filters["course_id"])
    if filters.get("class_id"):
        conditions.append(Enrollment.class_id == filters["class_id"])
    return conditions


def _apply_limit(statement: Any, limit: int | None) -> Any:
    return statement.limit(limit) if limit else statement


def _count(db: Session, model: Any, conditions: Sequence[Any]) -> int:
    return int(
        db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0
    )


def _student_names(student: Student) -> tuple[str, str]:
    financial = ""
    names = []
    for link in sorted(student.guardian_links, key=lambda item: item.guardian.name.lower()):
        name = link.guardian.name
        names.append(f"{name} (financeiro)" if link.is_financial else name)
        if link.is_financial:
            financial = name
    return financial or "—", "; ".join(names) or "—"


def _changes_text(raw: str | None) -> str:
    if not raw:
        return "—"
    import json

    try:
        changes = json.loads(raw)
    except (TypeError, ValueError):
        return raw
    if not isinstance(changes, list):
        return raw
    parts = []
    for item in changes:
        if not isinstance(item, dict):
            continue
        label = item.get("label") or item.get("field") or "Campo"
        before = item.get("before", "—")
        after = item.get("after", "—")
        parts.append(f"{label}: {before} → {after}")
    return "; ".join(parts) or "—"


# --- Construtores por relatório -------------------------------------------------


def _report_alunos(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    conditions: list[Any] = []
    if filters.get("q"):
        conditions.append(_student_search(filters["q"]))
    if filters.get("status") == "active":
        conditions.append(Student.active.is_(True))
    elif filters.get("status") == "inactive":
        conditions.append(Student.active.is_(False))
    enrollment_conditions = _enrollment_filter_conditions(filters)
    if enrollment_conditions:
        conditions.append(
            Student.id.in_(select(Enrollment.student_id).where(*enrollment_conditions))
        )

    total = _count(db, Student, conditions)
    statement = (
        select(Student)
        .where(*conditions)
        .options(
            selectinload(Student.guardian_links).selectinload(StudentGuardian.guardian)
        )
        .order_by(func.lower(Student.name), Student.id)
    )
    students = list(db.scalars(_apply_limit(statement, limit)))
    rows = []
    for student in students:
        financial, names = _student_names(student)
        city = " · ".join(
            part for part in (student.city, student.state) if part
        ) or "—"
        rows.append(
            {
                "name": student.name,
                "cpf": format_cpf(student.cpf) if student.cpf else "—",
                "birth_date": student.birth_date,
                "phone": format_phone(student.phone) if student.phone else "—",
                "email": student.email or "—",
                "city": city,
                "status": "Ativo" if student.active else "Inativo",
                "financial": financial,
                "guardians": names,
            }
        )
    tables = [
        ReportTable(
            "Alunos",
            [
                ReportColumn("name", "Aluno", weight=1.4),
                ReportColumn("cpf", "CPF"),
                ReportColumn("birth_date", "Nascimento", "date"),
                ReportColumn("phone", "Telefone"),
                ReportColumn("email", "E-mail", weight=1.3),
                ReportColumn("city", "Cidade"),
                ReportColumn("status", "Situação"),
                ReportColumn("financial", "Responsável financeiro", weight=1.2),
                ReportColumn("guardians", "Responsáveis", weight=1.6),
            ],
            rows,
            total_rows=total,
            limited=bool(limit and total > limit),
        )
    ]
    active = _count(db, Student, conditions + [Student.active.is_(True)])
    summary = [
        {"label": "Alunos encontrados", "value": str(total), "hint": "Registros no filtro"},
        {"label": "Ativos", "value": str(active), "hint": "Situação ativa"},
        {"label": "Inativos", "value": str(total - active), "hint": "Situação inativa"},
    ]
    return tables, summary


def _report_responsaveis(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    conditions: list[Any] = []
    if filters.get("q"):
        conditions.append(_guardian_search(filters["q"]))
    if filters.get("status") == "active":
        conditions.append(Guardian.active.is_(True))
    elif filters.get("status") == "inactive":
        conditions.append(Guardian.active.is_(False))
    if filters.get("student_id"):
        conditions.append(
            Guardian.id.in_(
                select(StudentGuardian.guardian_id).where(
                    StudentGuardian.student_id == filters["student_id"]
                )
            )
        )
    total = _count(db, Guardian, conditions)
    statement = (
        select(Guardian)
        .where(*conditions)
        .options(
            selectinload(Guardian.student_links).selectinload(StudentGuardian.student)
        )
        .order_by(func.lower(Guardian.name), Guardian.id)
    )
    guardians = list(db.scalars(_apply_limit(statement, limit)))
    rows = []
    for guardian in guardians:
        linked = []
        for link in sorted(
            guardian.student_links, key=lambda item: item.student.name.lower()
        ):
            linked.append(
                f"{link.student.name}{' (financeiro)' if link.is_financial else ''}"
            )
        rows.append(
            {
                "name": guardian.name,
                "cpf": format_cpf(guardian.cpf) if guardian.cpf else "—",
                "phone": format_phone(guardian.phone_primary)
                if guardian.phone_primary
                else "—",
                "whatsapp": format_phone(guardian.whatsapp) if guardian.whatsapp else "—",
                "email": guardian.email or "—",
                "city": " · ".join(
                    part for part in (guardian.city, guardian.state) if part
                )
                or "—",
                "status": "Ativo" if guardian.active else "Inativo",
                "students": "; ".join(linked) or "—",
            }
        )
    tables = [
        ReportTable(
            "Responsáveis",
            [
                ReportColumn("name", "Responsável", weight=1.5),
                ReportColumn("cpf", "CPF"),
                ReportColumn("phone", "Telefone"),
                ReportColumn("whatsapp", "WhatsApp"),
                ReportColumn("email", "E-mail", weight=1.3),
                ReportColumn("city", "Cidade"),
                ReportColumn("status", "Situação"),
                ReportColumn("students", "Alunos vinculados", weight=2.0),
            ],
            rows,
            total_rows=total,
            limited=bool(limit and total > limit),
        )
    ]
    active = _count(db, Guardian, conditions + [Guardian.active.is_(True)])
    summary = [
        {
            "label": "Responsáveis encontrados",
            "value": str(total),
            "hint": "Registros no filtro",
        },
        {"label": "Ativos", "value": str(active), "hint": "Situação ativa"},
        {"label": "Inativos", "value": str(total - active), "hint": "Situação inativa"},
    ]
    return tables, summary


def _report_professores(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    conditions: list[Any] = []
    if filters.get("q"):
        searches = [
            text_condition(Teacher.name, filters["q"]),
            text_condition(Teacher.email, filters["q"]),
        ]
        phone = digits_condition(Teacher.phone, filters["q"])
        if phone is not None:
            searches.append(phone)
        conditions.append(or_(*searches))
    if filters.get("status") == "active":
        conditions.append(Teacher.active.is_(True))
    elif filters.get("status") == "inactive":
        conditions.append(Teacher.active.is_(False))
    if filters.get("course_id"):
        conditions.append(
            Teacher.id.in_(
                select(CourseClass.teacher_id).where(
                    CourseClass.course_id == filters["course_id"]
                )
            )
        )
    total = _count(db, Teacher, conditions)
    statement = (
        select(Teacher)
        .where(*conditions)
        .options(selectinload(Teacher.classes).selectinload(CourseClass.course))
        .order_by(func.lower(Teacher.name), Teacher.id)
    )
    teachers = list(db.scalars(_apply_limit(statement, limit)))
    rows = []
    for teacher in teachers:
        classes = sorted(teacher.classes, key=lambda item: item.name.lower())
        rows.append(
            {
                "name": teacher.name,
                "phone": format_phone(teacher.phone) if teacher.phone else "—",
                "email": teacher.email or "—",
                "status": "Ativo" if teacher.active else "Inativo",
                "classes": "; ".join(
                    f"{item.name} ({item.course.name})" for item in classes
                )
                or "—",
                "class_count": len(classes),
            }
        )
    tables = [
        ReportTable(
            "Professores",
            [
                ReportColumn("name", "Professor", weight=1.5),
                ReportColumn("phone", "Telefone"),
                ReportColumn("email", "E-mail", weight=1.3),
                ReportColumn("status", "Situação"),
                ReportColumn("classes", "Turmas associadas", weight=2.4),
                ReportColumn("class_count", "Qtd.", "int", align="right"),
            ],
            rows,
            total_rows=total,
            limited=bool(limit and total > limit),
        )
    ]
    active = _count(db, Teacher, conditions + [Teacher.active.is_(True)])
    summary = [
        {"label": "Professores", "value": str(total), "hint": "Registros no filtro"},
        {"label": "Ativos", "value": str(active), "hint": "Situação ativa"},
        {"label": "Inativos", "value": str(total - active), "hint": "Situação inativa"},
    ]
    return tables, summary


def _report_cursos_turmas(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    course_conditions: list[Any] = []
    if filters.get("course_id"):
        course_conditions.append(Course.id == filters["course_id"])
    class_conditions: list[Any] = []
    if filters.get("course_id"):
        class_conditions.append(CourseClass.course_id == filters["course_id"])
    if filters.get("status") == "active":
        class_conditions.append(CourseClass.active.is_(True))
    elif filters.get("status") == "inactive":
        class_conditions.append(CourseClass.active.is_(False))

    class_counts = dict(
        db.execute(
            select(CourseClass.course_id, func.count(CourseClass.id))
            .where(*class_conditions)
            .group_by(CourseClass.course_id)
        ).all()
    )
    active_by_course = dict(
        db.execute(
            select(CourseClass.course_id, func.count(Enrollment.id))
            .join(Enrollment, Enrollment.class_id == CourseClass.id)
            .where(Enrollment.status == "active", *class_conditions)
            .group_by(CourseClass.course_id)
        ).all()
    )
    active_by_class = dict(
        db.execute(
            select(Enrollment.class_id, func.count(Enrollment.id))
            .where(Enrollment.status == "active")
            .group_by(Enrollment.class_id)
        ).all()
    )

    total_courses = _count(db, Course, course_conditions)
    course_statement = (
        select(Course)
        .where(*course_conditions)
        .order_by(func.lower(Course.name), Course.id)
    )
    courses = list(db.scalars(_apply_limit(course_statement, limit)))
    course_rows = [
        {
            "name": course.name,
            "workload": course.workload_hours if course.workload_hours is not None else "—",
            "duration": course.duration_months
            if course.duration_months is not None
            else "—",
            "price": course.default_price_cents,
            "status": "Ativo" if course.active else "Inativo",
            "classes": int(class_counts.get(course.id, 0)),
            "enrollments": int(active_by_course.get(course.id, 0)),
        }
        for course in courses
    ]

    total_classes = _count(db, CourseClass, class_conditions)
    class_statement = (
        select(CourseClass)
        .where(*class_conditions)
        .options(
            selectinload(CourseClass.course),
            selectinload(CourseClass.teacher),
        )
        .order_by(
            CourseClass.course_id,
            func.lower(CourseClass.name),
            CourseClass.id,
        )
    )
    classes = list(db.scalars(_apply_limit(class_statement, limit)))
    class_rows = []
    for class_group in classes:
        active = int(active_by_class.get(class_group.id, 0))
        class_rows.append(
            {
                "course": class_group.course.name,
                "name": class_group.name,
                "teacher": class_group.teacher.name if class_group.teacher else "—",
                "weekdays": class_group.weekdays,
                "time": f"{class_group.start_time.strftime('%H:%M')}–"
                f"{class_group.end_time.strftime('%H:%M')}",
                "start_date": class_group.start_date,
                "end_date": class_group.end_date,
                "capacity": class_group.capacity,
                "enrollments": active,
                "available": max(0, class_group.capacity - active),
                "status": "Ativa" if class_group.active else "Inativa",
            }
        )

    all_class_sizes = db.execute(
        select(CourseClass.id, CourseClass.capacity).where(*class_conditions)
    ).all()
    class_capacity_total = sum(int(capacity) for _, capacity in all_class_sizes)
    class_active_total = sum(
        int(active_by_class.get(class_id, 0)) for class_id, _ in all_class_sizes
    )
    class_available_total = sum(
        max(0, int(capacity) - int(active_by_class.get(class_id, 0)))
        for class_id, capacity in all_class_sizes
    )
    course_totals = {
        "_label": "Total",
        "classes": sum(int(value) for value in class_counts.values()),
        "enrollments": sum(int(value) for value in active_by_course.values()),
    }
    class_totals = {
        "_label": "Total",
        "capacity": class_capacity_total,
        "enrollments": class_active_total,
        "available": class_available_total,
    }
    tables = [
        ReportTable(
            "Cursos",
            [
                ReportColumn("name", "Curso", weight=1.8),
                ReportColumn("workload", "Carga horária", "int", align="right"),
                ReportColumn("duration", "Duração (meses)", "int", align="right"),
                ReportColumn("price", "Valor de referência", "money", align="right"),
                ReportColumn("status", "Situação"),
                ReportColumn("classes", "Turmas", "int", align="right"),
                ReportColumn("enrollments", "Matrículas ativas", "int", align="right"),
            ],
            course_rows,
            total_rows=total_courses,
            totals=course_totals,
            limited=bool(limit and total_courses > limit),
        ),
        ReportTable(
            "Turmas",
            [
                ReportColumn("course", "Curso", weight=1.4),
                ReportColumn("name", "Turma", weight=1.3),
                ReportColumn("teacher", "Professor", weight=1.2),
                ReportColumn("weekdays", "Dias"),
                ReportColumn("time", "Horário"),
                ReportColumn("start_date", "Início", "date"),
                ReportColumn("end_date", "Fim", "date"),
                ReportColumn("capacity", "Capacidade", "int", align="right"),
                ReportColumn("enrollments", "Matrículas", "int", align="right"),
                ReportColumn("available", "Vagas", "int", align="right"),
                ReportColumn("status", "Situação"),
            ],
            class_rows,
            total_rows=total_classes,
            totals=class_totals,
            limited=bool(limit and total_classes > limit),
        ),
    ]
    summary = [
        {"label": "Cursos", "value": str(total_courses), "hint": "Cursos no filtro"},
        {"label": "Turmas", "value": str(total_classes), "hint": "Turmas no filtro"},
        {
            "label": "Matrículas ativas",
            "value": str(sum(active_by_course.values())),
            "hint": "Somente matrículas ativas",
        },
    ]
    return tables, summary


def _report_matriculas(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    conditions = _enrollment_filter_conditions(filters)
    if filters.get("q"):
        conditions.append(
            Enrollment.student_id.in_(select(Student.id).where(_student_search(filters["q"])))
        )
    if filters.get("status") and filters["status"] != "all":
        conditions.append(Enrollment.status == filters["status"])
    conditions.extend(
        _date_range(Enrollment.start_date, filters.get("start"), filters.get("end"))
    )
    total = _count(db, Enrollment, conditions)
    statement = (
        select(Enrollment)
        .join(Student, Student.id == Enrollment.student_id)
        .where(*conditions)
        .options(
            selectinload(Enrollment.student),
            selectinload(Enrollment.course),
            selectinload(Enrollment.class_group),
            selectinload(Enrollment.status_periods),
        )
        .order_by(func.lower(Student.name), Enrollment.id)
    )
    enrollments = list(db.scalars(_apply_limit(statement, limit)))
    rows = []
    for enrollment in enrollments:
        end_date = None
        if enrollment.status in TERMINAL_STATUSES:
            periods = [
                period
                for period in enrollment.status_periods
                if period.status == enrollment.status
            ]
            if periods:
                end_date = max(period.valid_from for period in periods)
        rows.append(
            {
                "student": enrollment.student.name,
                "course": enrollment.course.name,
                "class": enrollment.class_group.name,
                "enrollment_date": enrollment.enrollment_date,
                "start_date": enrollment.start_date,
                "end_date": end_date,
                "contracted": enrollment.contracted_value_cents,
                "discount": enrollment.discount_cents,
                "final": enrollment.final_value_cents,
                "due_day": f"Dia {enrollment.due_day}",
                "status": status_label(enrollment.status),
            }
        )
    aggregate = db.execute(
        select(
            func.count(Enrollment.id),
            func.coalesce(func.sum(Enrollment.contracted_value_cents), 0),
            func.coalesce(func.sum(Enrollment.discount_cents), 0),
            func.coalesce(func.sum(Enrollment.final_value_cents), 0),
        ).where(*conditions)
    ).one()
    totals = {
        "_label": "Total",
        "contracted": int(aggregate[1]),
        "discount": int(aggregate[2]),
        "final": int(aggregate[3]),
    }
    tables = [
        ReportTable(
            "Matrículas",
            [
                ReportColumn("student", "Aluno", weight=1.4),
                ReportColumn("course", "Curso", weight=1.2),
                ReportColumn("class", "Turma", weight=1.1),
                ReportColumn("enrollment_date", "Matrícula", "date"),
                ReportColumn("start_date", "Início", "date"),
                ReportColumn("end_date", "Término", "date"),
                ReportColumn("contracted", "Contratado", "money", align="right"),
                ReportColumn("discount", "Desconto", "money", align="right"),
                ReportColumn("final", "Valor final", "money", align="right"),
                ReportColumn("due_day", "Vencimento"),
                ReportColumn("status", "Situação"),
            ],
            rows,
            total_rows=total,
            totals=totals,
            limited=bool(limit and total > limit),
        )
    ]
    status_counts = dict(
        db.execute(
            select(Enrollment.status, func.count(Enrollment.id))
            .where(*conditions)
            .group_by(Enrollment.status)
        ).all()
    )
    summary = [
        {"label": "Matrículas", "value": str(total), "hint": "Registros no filtro"},
        {
            "label": "Ativas",
            "value": str(status_counts.get("active", 0)),
            "hint": "Somente ativas ocupam vaga",
        },
        {
            "label": "Suspensas",
            "value": str(status_counts.get("suspended", 0)),
            "hint": "Afastamentos",
        },
        {
            "label": "Valor final",
            "value": _money(totals["final"]),
            "hint": "Soma das matrículas filtradas",
        },
    ]
    return tables, summary


def _report_historico(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    conditions: list[Any] = []
    enrollment_conditions = _enrollment_filter_conditions(filters)
    if filters.get("q"):
        enrollment_conditions.append(
            Enrollment.student_id.in_(select(Student.id).where(_student_search(filters["q"])))
        )
    if enrollment_conditions:
        conditions.append(
            EnrollmentHistory.enrollment_id.in_(
                select(Enrollment.id).where(*enrollment_conditions)
            )
        )
    if filters.get("source") and filters["source"] != "all":
        conditions.append(EnrollmentHistory.source == filters["source"])
    if filters.get("start"):
        conditions.append(
            EnrollmentHistory.changed_at
            >= datetime.combine(filters["start"], dt_time.min)
        )
    if filters.get("end"):
        conditions.append(
            EnrollmentHistory.changed_at
            <= datetime.combine(filters["end"], dt_time.max)
        )
    total = _count(db, EnrollmentHistory, conditions)
    statement = (
        select(EnrollmentHistory)
        .where(*conditions)
        .options(
            selectinload(EnrollmentHistory.enrollment).selectinload(Enrollment.student),
            selectinload(EnrollmentHistory.enrollment).selectinload(Enrollment.course),
            selectinload(EnrollmentHistory.enrollment).selectinload(
                Enrollment.class_group
            ),
        )
        .order_by(EnrollmentHistory.changed_at.desc(), EnrollmentHistory.id.desc())
    )
    history = list(db.scalars(_apply_limit(statement, limit)))
    rows = []
    for item in history:
        enrollment = item.enrollment
        status_change = "—"
        if item.from_status or item.to_status:
            status_change = (
                f"{status_label(item.from_status) if item.from_status else '—'} → "
                f"{status_label(item.to_status) if item.to_status else '—'}"
            )
        rows.append(
            {
                "changed_at": item.changed_at,
                "student": enrollment.student.name,
                "course": enrollment.course.name,
                "class": enrollment.class_group.name,
                "source": source_label(item.source),
                "status_change": status_change,
                "justification": item.justification or "—",
                "changes": _changes_text(item.changes),
                "actor": item.actor,
            }
        )
    tables = [
        ReportTable(
            "Histórico",
            [
                ReportColumn("changed_at", "Data/hora", "datetime", weight=1.1),
                ReportColumn("student", "Aluno", weight=1.3),
                ReportColumn("course", "Curso", weight=1.1),
                ReportColumn("class", "Turma", weight=1.0),
                ReportColumn("source", "Tipo", weight=1.0),
                ReportColumn("status_change", "Situação", weight=1.2),
                ReportColumn("justification", "Justificativa", weight=1.4),
                ReportColumn("changes", "Alterações", weight=2.2),
                ReportColumn("actor", "Autor", weight=0.8),
            ],
            rows,
            total_rows=total,
            limited=bool(limit and total > limit),
        )
    ]
    source_counts = dict(
        db.execute(
            select(EnrollmentHistory.source, func.count(EnrollmentHistory.id))
            .where(*conditions)
            .group_by(EnrollmentHistory.source)
        ).all()
    )
    summary = [
        {"label": "Eventos", "value": str(total), "hint": "Registros no filtro"},
        {
            "label": "Transferências",
            "value": str(source_counts.get("transfer", 0)),
            "hint": "Mudanças de turma",
        },
        {
            "label": "Situações",
            "value": str(source_counts.get("status", 0)),
            "hint": "Suspensões, retornos e conclusões",
        },
        {
            "label": "Alterações",
            "value": str(source_counts.get("update", 0)),
            "hint": "Edições de dados e valores",
        },
    ]
    return tables, summary


def _invoice_conditions(filters: dict[str, Any], paid: Any) -> list[Any]:
    conditions: list[Any] = []
    if filters.get("q"):
        conditions.append(Invoice.student_id.in_(select(Student.id).where(_student_search(filters["q"]))))
    conditions.extend(
        _competence_range(
            Invoice.competence,
            filters.get("competence_start"),
            filters.get("competence_end"),
        )
    )
    enrollment_conditions = _enrollment_filter_conditions(filters)
    if enrollment_conditions:
        conditions.append(
            Invoice.enrollment_id.in_(select(Enrollment.id).where(*enrollment_conditions))
        )
    return conditions


def _report_contas_receber(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    today = today_sao_paulo()
    paid = invoice_service.paid_expression()
    conditions = _invoice_conditions(filters, paid)
    status = filters.get("status") or "all"
    if status != "all":
        conditions.extend(invoice_service.status_conditions(status, paid, today))
    total = _count(db, Invoice, conditions)
    statement = (
        select(Invoice, paid)
        .where(*conditions)
        .options(
            selectinload(Invoice.student),
            selectinload(Invoice.enrollment).selectinload(Enrollment.course),
            selectinload(Invoice.enrollment).selectinload(Enrollment.class_group),
        )
        .order_by(Invoice.competence.desc(), Invoice.due_date.desc(), Invoice.id.desc())
    )
    rows_data = db.execute(_apply_limit(statement, limit)).all()
    rows = []
    for invoice, paid_value in rows_data:
        view = invoice_service.make_view(invoice, int(paid_value), today)
        rows.append(
            {
                "competence": competence_label(invoice.competence),
                "due_date": invoice.due_date,
                "student": invoice.student.name,
                "enrollment": f"#{invoice.enrollment_id} · "
                f"{invoice.enrollment.enrollment_date.strftime('%d/%m/%Y')}",
                "course": invoice.enrollment.course.name,
                "class": invoice.enrollment.class_group.name,
                "original": invoice.original_value_cents,
                "discount": invoice.discount_cents,
                "total": invoice.total_cents,
                "paid": view.paid_cents,
                "balance": view.balance_cents,
                "status": view.status_label,
            }
        )
    totals_row = db.execute(
        select(
            func.coalesce(func.sum(Invoice.original_value_cents), 0),
            func.coalesce(func.sum(Invoice.discount_cents), 0),
            func.coalesce(func.sum(Invoice.total_cents), 0),
            func.coalesce(func.sum(paid), 0),
        ).where(*conditions)
    ).one()
    total_cents = int(totals_row[2])
    paid_cents = int(totals_row[3])
    totals = {
        "_label": "Total",
        "original": int(totals_row[0]),
        "discount": int(totals_row[1]),
        "total": total_cents,
        "paid": paid_cents,
        "balance": max(0, total_cents - paid_cents),
    }
    tables = [
        ReportTable(
            "Contas a receber",
            [
                ReportColumn("competence", "Competência"),
                ReportColumn("due_date", "Vencimento", "date"),
                ReportColumn("student", "Aluno", weight=1.4),
                ReportColumn("enrollment", "Matrícula"),
                ReportColumn("course", "Curso", weight=1.1),
                ReportColumn("class", "Turma", weight=1.0),
                ReportColumn("original", "Valor original", "money", align="right"),
                ReportColumn("discount", "Desconto", "money", align="right"),
                ReportColumn("total", "Total", "money", align="right"),
                ReportColumn("paid", "Pago", "money", align="right"),
                ReportColumn("balance", "Saldo", "money", align="right"),
                ReportColumn("status", "Situação"),
            ],
            rows,
            total_rows=total,
            totals=totals,
            limited=bool(limit and total > limit),
        )
    ]
    overdue = db.execute(
        select(func.coalesce(func.sum(Invoice.total_cents - paid), 0)).where(
            *conditions, Invoice.due_date < today, paid < Invoice.total_cents
        )
    ).scalar()
    summary = [
        {"label": "Cobranças", "value": str(total), "hint": "Registros no filtro"},
        {"label": "Total cobrado", "value": _money(total_cents), "hint": "Valor das cobranças"},
        {"label": "Recebido", "value": _money(paid_cents), "hint": "Líquido de estornos"},
        {
            "label": "Saldo",
            "value": _money(max(0, total_cents - paid_cents)),
            "hint": "Vencido: " + _money(int(overdue or 0)),
        },
    ]
    return tables, summary


def _report_inadimplencia(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    today = today_sao_paulo()
    paid = invoice_service.paid_expression()
    conditions = _invoice_conditions(filters, paid)
    conditions.extend([paid < Invoice.total_cents, Invoice.due_date < today])
    conditions.extend(
        _date_range(Invoice.due_date, filters.get("start"), filters.get("end"))
    )
    total = _count(db, Invoice, conditions)
    statement = (
        select(Invoice, paid)
        .where(*conditions)
        .options(
            selectinload(Invoice.student)
            .selectinload(Student.guardian_links)
            .selectinload(StudentGuardian.guardian),
            selectinload(Invoice.enrollment).selectinload(Enrollment.course),
            selectinload(Invoice.enrollment).selectinload(Enrollment.class_group),
        )
        .order_by(Invoice.due_date.asc(), Invoice.id.asc())
    )
    rows_data = db.execute(_apply_limit(statement, limit)).all()
    rows = []
    for invoice, paid_value in rows_data:
        view = invoice_service.make_view(invoice, int(paid_value), today)
        guardian = invoice.student.financial_guardian
        rows.append(
            {
                "student": invoice.student.name,
                "guardian": guardian.name if guardian else "—",
                "course": invoice.enrollment.course.name,
                "class": invoice.enrollment.class_group.name,
                "competence": competence_label(invoice.competence),
                "due_date": invoice.due_date,
                "days_late": (today - invoice.due_date).days,
                "original": invoice.original_value_cents,
                "total": invoice.total_cents,
                "paid": view.paid_cents,
                "balance": view.balance_cents,
            }
        )
    totals_row = db.execute(
        select(
            func.coalesce(func.sum(Invoice.original_value_cents), 0),
            func.coalesce(func.sum(Invoice.total_cents), 0),
            func.coalesce(func.sum(paid), 0),
        ).where(*conditions)
    ).one()
    total_cents = int(totals_row[1])
    paid_cents = int(totals_row[2])
    totals = {
        "_label": "Total",
        "original": int(totals_row[0]),
        "total": total_cents,
        "paid": paid_cents,
        "balance": max(0, total_cents - paid_cents),
    }
    tables = [
        ReportTable(
            "Cobranças vencidas",
            [
                ReportColumn("student", "Aluno", weight=1.4),
                ReportColumn("guardian", "Responsável financeiro", weight=1.5),
                ReportColumn("course", "Curso", weight=1.1),
                ReportColumn("class", "Turma", weight=1.0),
                ReportColumn("competence", "Competência"),
                ReportColumn("due_date", "Vencimento", "date"),
                ReportColumn("days_late", "Atraso (dias)", "int", align="right"),
                ReportColumn("original", "Valor original", "money", align="right"),
                ReportColumn("total", "Total", "money", align="right"),
                ReportColumn("paid", "Recebido", "money", align="right"),
                ReportColumn("balance", "Saldo", "money", align="right"),
            ],
            rows,
            total_rows=total,
            totals=totals,
            limited=bool(limit and total > limit),
        )
    ]
    students = int(
        db.scalar(
            select(func.count(func.distinct(Invoice.student_id))).where(*conditions)
        )
        or 0
    )
    oldest = db.scalar(select(func.min(Invoice.due_date)).where(*conditions))
    max_days = (today - oldest).days if oldest else 0
    summary = [
        {"label": "Cobranças vencidas", "value": str(total), "hint": "Com saldo em aberto"},
        {"label": "Total em aberto", "value": _money(totals["balance"]), "hint": "Saldo devedor"},
        {"label": "Alunos", "value": str(students), "hint": "Alunos distintos"},
        {"label": "Maior atraso", "value": f"{max_days} dia(s)", "hint": "Vencimento mais antigo"},
    ]
    return tables, summary


def _report_recebimentos(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    conditions: list[Any] = []
    conditions.extend(
        _date_range(Payment.payment_date, filters.get("start"), filters.get("end"))
    )
    if filters.get("method") and filters["method"] != "all":
        conditions.append(Payment.method == filters["method"])
    invoice_enrollment: list[Any] = []
    if filters.get("q"):
        invoice_enrollment.append(
            Invoice.student_id.in_(select(Student.id).where(_student_search(filters["q"])))
        )
    if filters.get("course_id"):
        invoice_enrollment.append(Enrollment.course_id == filters["course_id"])
    if filters.get("class_id"):
        invoice_enrollment.append(Enrollment.class_id == filters["class_id"])
    if invoice_enrollment:
        conditions.append(
            Payment.invoice_id.in_(
                select(Invoice.id)
                .join(Enrollment, Enrollment.id == Invoice.enrollment_id)
                .where(*invoice_enrollment)
            )
        )
    total = _count(db, Payment, conditions)
    statement = (
        select(
            Payment,
            Invoice,
            Student,
            Enrollment,
            CourseClass,
            Course,
            Receipt,
            PaymentReversal,
        )
        .join(Invoice, Invoice.id == Payment.invoice_id)
        .join(Student, Student.id == Invoice.student_id)
        .join(Enrollment, Enrollment.id == Invoice.enrollment_id)
        .join(CourseClass, CourseClass.id == Enrollment.class_id)
        .join(Course, Course.id == Enrollment.course_id)
        .outerjoin(Receipt, Receipt.payment_id == Payment.id)
        .outerjoin(PaymentReversal, PaymentReversal.payment_id == Payment.id)
        .where(*conditions)
        .order_by(Payment.payment_date.desc(), Payment.id.desc())
    )
    rows_data = db.execute(_apply_limit(statement, limit)).all()
    rows = []
    for payment, invoice, _student, _enrollment, class_group, course, receipt, reversal in rows_data:
        net = payment.amount_cents - (reversal.amount_cents if reversal else 0)
        receipt_text = "—"
        if receipt:
            receipt_text = f"Recibo {receipt.number:06d}"
            if receipt.cancelled_at is not None:
                receipt_text += " (cancelado)"
        rows.append(
            {
                "payment_date": payment.payment_date,
                "student": _student.name,
                "competence": competence_label(invoice.competence),
                "course": course.name,
                "class": class_group.name,
                "amount": payment.amount_cents,
                "net": net,
                "method": PAYMENT_METHODS.get(payment.method, payment.method),
                "receipt": receipt_text,
                "status": "Estornado" if reversal else "Recebido",
            }
        )
    gross = int(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount_cents), 0)).where(*conditions)
        )
        or 0
    )
    reversal_total = int(
        db.scalar(
            select(func.coalesce(func.sum(PaymentReversal.amount_cents), 0))
            .join(Payment, Payment.id == PaymentReversal.payment_id)
            .where(*conditions)
        )
        or 0
    )
    reversed_count = int(
        db.scalar(
            select(func.count(PaymentReversal.id))
            .join(Payment, Payment.id == PaymentReversal.payment_id)
            .where(*conditions)
        )
        or 0
    )
    totals = {
        "_label": "Total",
        "amount": gross,
        "net": gross - reversal_total,
    }
    tables = [
        ReportTable(
            "Recebimentos",
            [
                ReportColumn("payment_date", "Data", "date"),
                ReportColumn("student", "Aluno", weight=1.4),
                ReportColumn("competence", "Competência"),
                ReportColumn("course", "Curso", weight=1.1),
                ReportColumn("class", "Turma", weight=1.0),
                ReportColumn("amount", "Valor", "money", align="right"),
                ReportColumn("net", "Líquido", "money", align="right"),
                ReportColumn("method", "Meio"),
                ReportColumn("receipt", "Recibo"),
                ReportColumn("status", "Situação"),
            ],
            rows,
            total_rows=total,
            totals=totals,
            limited=bool(limit and total > limit),
        )
    ]
    summary = [
        {"label": "Recebimentos", "value": str(total), "hint": "Pagamentos no filtro"},
        {"label": "Valor bruto", "value": _money(gross), "hint": "Pagamentos registrados"},
        {"label": "Líquido", "value": _money(gross - reversal_total), "hint": "Após estornos"},
        {"label": "Estornados", "value": str(reversed_count), "hint": "Pagamentos estornados"},
    ]
    return tables, summary


def _report_estornos(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    conditions: list[Any] = []
    conditions.extend(
        _date_range(PaymentReversal.reversal_date, filters.get("start"), filters.get("end"))
    )
    invoice_enrollment: list[Any] = []
    if filters.get("q"):
        invoice_enrollment.append(
            Invoice.student_id.in_(select(Student.id).where(_student_search(filters["q"])))
        )
    if filters.get("course_id"):
        invoice_enrollment.append(Enrollment.course_id == filters["course_id"])
    if filters.get("class_id"):
        invoice_enrollment.append(Enrollment.class_id == filters["class_id"])
    if invoice_enrollment:
        conditions.append(
            PaymentReversal.payment_id.in_(
                select(Payment.id)
                .join(Invoice, Invoice.id == Payment.invoice_id)
                .join(Enrollment, Enrollment.id == Invoice.enrollment_id)
                .where(*invoice_enrollment)
            )
        )
    total = _count(db, PaymentReversal, conditions)
    statement = (
        select(
            PaymentReversal,
            Payment,
            Receipt,
            Invoice,
            Student,
            Enrollment,
            CourseClass,
            Course,
        )
        .join(Payment, Payment.id == PaymentReversal.payment_id)
        .join(Invoice, Invoice.id == Payment.invoice_id)
        .join(Student, Student.id == Invoice.student_id)
        .join(Enrollment, Enrollment.id == Invoice.enrollment_id)
        .join(CourseClass, CourseClass.id == Enrollment.class_id)
        .join(Course, Course.id == Enrollment.course_id)
        .outerjoin(Receipt, Receipt.payment_id == Payment.id)
        .where(*conditions)
        .order_by(PaymentReversal.reversal_date.desc(), PaymentReversal.id.desc())
    )
    rows_data = db.execute(_apply_limit(statement, limit)).all()
    rows = []
    for reversal, payment, receipt, invoice, student, _enrollment, class_group, course in rows_data:
        receipt_text = "—"
        if receipt:
            receipt_text = f"Recibo {receipt.number:06d}"
            if receipt.cancelled_at is not None:
                receipt_text += " (cancelado)"
        rows.append(
            {
                "reversal_date": reversal.reversal_date,
                "student": student.name,
                "competence": competence_label(invoice.competence),
                "course": course.name,
                "class": class_group.name,
                "amount": reversal.amount_cents,
                "reason": reversal.reason,
                "payment": f"{payment.payment_date.strftime('%d/%m/%Y')} · #{payment.id}",
                "receipt": receipt_text,
            }
        )
    total_value = int(
        db.scalar(
            select(func.coalesce(func.sum(PaymentReversal.amount_cents), 0)).where(
                *conditions
            )
        )
        or 0
    )
    tables = [
        ReportTable(
            "Estornos",
            [
                ReportColumn("reversal_date", "Data", "date"),
                ReportColumn("student", "Aluno", weight=1.4),
                ReportColumn("competence", "Competência"),
                ReportColumn("course", "Curso", weight=1.1),
                ReportColumn("class", "Turma", weight=1.0),
                ReportColumn("amount", "Valor", "money", align="right"),
                ReportColumn("reason", "Motivo", weight=1.8),
                ReportColumn("payment", "Pagamento"),
                ReportColumn("receipt", "Recibo"),
            ],
            rows,
            total_rows=total,
            totals={"_label": "Total", "amount": total_value},
            limited=bool(limit and total > limit),
        )
    ]
    summary = [
        {"label": "Estornos", "value": str(total), "hint": "Lançamentos no filtro"},
        {"label": "Valor estornado", "value": _money(total_value), "hint": "Soma dos estornos"},
    ]
    return tables, summary


def _report_resumo_financeiro(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    today = today_sao_paulo()
    paid = invoice_service.paid_expression()
    invoice_conditions = _invoice_conditions(filters, paid)
    invoice_rows = db.execute(
        select(
            Invoice.competence,
            Invoice.total_cents,
            Invoice.due_date,
            paid,
        ).where(*invoice_conditions)
    ).all()

    payment_conditions: list[Any] = []
    payment_conditions.extend(
        _date_range(Payment.payment_date, filters.get("start"), filters.get("end"))
    )
    if filters.get("course_id") or filters.get("class_id"):
        enrollment_conditions = _enrollment_filter_conditions(filters)
        payment_conditions.append(
            Payment.invoice_id.in_(
                select(Invoice.id)
                .join(Enrollment, Enrollment.id == Invoice.enrollment_id)
                .where(*enrollment_conditions)
            )
        )
    payment_rows = db.execute(
        select(Invoice.competence, func.coalesce(func.sum(Payment.amount_cents), 0))
        .join(Invoice, Invoice.id == Payment.invoice_id)
        .where(*payment_conditions)
        .group_by(Invoice.competence)
    ).all()

    reversal_conditions: list[Any] = []
    reversal_conditions.extend(
        _date_range(
            PaymentReversal.reversal_date, filters.get("start"), filters.get("end")
        )
    )
    if filters.get("course_id") or filters.get("class_id"):
        enrollment_conditions = _enrollment_filter_conditions(filters)
        reversal_conditions.append(
            PaymentReversal.payment_id.in_(
                select(Payment.id)
                .join(Invoice, Invoice.id == Payment.invoice_id)
                .join(Enrollment, Enrollment.id == Invoice.enrollment_id)
                .where(*enrollment_conditions)
            )
        )
    reversal_rows = db.execute(
        select(Invoice.competence, func.coalesce(func.sum(PaymentReversal.amount_cents), 0))
        .join(Payment, Payment.id == PaymentReversal.payment_id)
        .join(Invoice, Invoice.id == Payment.invoice_id)
        .where(*reversal_conditions)
        .group_by(Invoice.competence)
    ).all()

    by_competence: dict[str, dict[str, int]] = {}
    for competence, total_cents, due_date, paid_value in invoice_rows:
        item = by_competence.setdefault(
            competence,
            {
                "count": 0,
                "charged": 0,
                "received": 0,
                "reversals": 0,
                "due": 0,
                "overdue": 0,
                "net": 0,
            },
        )
        item["count"] += 1
        item["charged"] += int(total_cents)
        balance = max(0, int(total_cents) - int(paid_value))
        if due_date < today:
            item["overdue"] += balance
        else:
            item["due"] += balance
    for competence, value in payment_rows:
        item = by_competence.setdefault(
            competence,
            {
                "count": 0,
                "charged": 0,
                "received": 0,
                "reversals": 0,
                "due": 0,
                "overdue": 0,
                "net": 0,
            },
        )
        item["received"] += int(value)
    for competence, value in reversal_rows:
        item = by_competence.setdefault(
            competence,
            {
                "count": 0,
                "charged": 0,
                "received": 0,
                "reversals": 0,
                "due": 0,
                "overdue": 0,
                "net": 0,
            },
        )
        item["reversals"] += int(value)

    rows = []
    for competence in sorted(by_competence, reverse=True):
        item = by_competence[competence]
        rows.append(
            {
                "competence": competence_label(competence),
                "count": item["count"],
                "charged": item["charged"],
                "received": item["received"],
                "reversals": item["reversals"],
                "net": item["received"] - item["reversals"],
                "due": item["due"],
                "overdue": item["overdue"],
            }
        )
    totals = {
        "_label": "Total",
        "count": sum(item["count"] for item in by_competence.values()),
        "charged": sum(item["charged"] for item in by_competence.values()),
        "received": sum(item["received"] for item in by_competence.values()),
        "reversals": sum(item["reversals"] for item in by_competence.values()),
        "net": sum(
            item["received"] - item["reversals"]
            for item in by_competence.values()
        ),
        "due": sum(item["due"] for item in by_competence.values()),
        "overdue": sum(item["overdue"] for item in by_competence.values()),
    }
    tables = [
        ReportTable(
            "Resumo por competência",
            [
                ReportColumn("competence", "Competência"),
                ReportColumn("count", "Cobranças", "int", align="right"),
                ReportColumn("charged", "Cobrado", "money", align="right"),
                ReportColumn("received", "Recebido bruto", "money", align="right"),
                ReportColumn("reversals", "Estornos", "money", align="right"),
                ReportColumn("net", "Recebido líquido", "money", align="right"),
                ReportColumn("due", "A vencer", "money", align="right"),
                ReportColumn("overdue", "Vencido", "money", align="right"),
            ],
            rows,
            total_rows=len(rows),
            totals=totals,
        )
    ]
    summary = [
        {
            "label": "Cobrado",
            "value": _money(totals["charged"]),
            "hint": "Cobranças geradas no filtro",
        },
        {
            "label": "Recebido bruto",
            "value": _money(totals["received"]),
            "hint": "Pagamentos no período",
        },
        {
            "label": "Estornos",
            "value": _money(totals["reversals"]),
            "hint": "Estornos no período",
        },
        {
            "label": "Recebido líquido",
            "value": _money(totals["net"]),
            "hint": "Recebido bruto − estornos",
        },
        {
            "label": "A vencer",
            "value": _money(totals["due"]),
            "hint": "Saldo com vencimento hoje/futuro",
        },
        {
            "label": "Vencido",
            "value": _money(totals["overdue"]),
            "hint": "Saldo com vencimento passado",
        },
    ]
    return tables, summary


def _report_frequencia_turma(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    class_id = filters.get("class_id")
    if not class_id:
        raise DomainError("Selecione a turma para gerar o relatório.")
    class_group = db.get(CourseClass, class_id)
    if class_group is None:
        raise DomainError("A turma selecionada não existe.")
    start = filters.get("start")
    end = filters.get("end")
    rows_data = attendance_service.class_report(
        db, class_id, start=start, end=end
    )
    total = len(rows_data)
    shown = rows_data[:limit] if limit else rows_data
    rows = [
        {
            "student": item["student"].name,
            "present": item["present"],
            "absent": item["absent"],
            "justified": item["justified"],
            "total": item["total"],
            "percent": item["percent"],
        }
        for item in shown
    ]
    totals = {
        "_label": "Total",
        "present": sum(item["present"] for item in rows_data),
        "absent": sum(item["absent"] for item in rows_data),
        "justified": sum(item["justified"] for item in rows_data),
        "total": sum(item["total"] for item in rows_data),
    }
    totals["percent"] = attendance_percent(totals["present"], totals["total"])
    tables = [
        ReportTable(
            f"Frequência · {class_group.name}",
            [
                ReportColumn("student", "Aluno", weight=1.8),
                ReportColumn("present", "Presenças", "int", align="right"),
                ReportColumn("absent", "Faltas", "int", align="right"),
                ReportColumn("justified", "Justificadas", "int", align="right"),
                ReportColumn("total", "Registros", "int", align="right"),
                ReportColumn("percent", "Frequência", "percent", align="right"),
            ],
            rows,
            total_rows=total,
            totals=totals,
            limited=bool(limit and total > limit),
        )
    ]
    summary_data = attendance_service.attendance_summary(
        db, class_id=class_id, start=start, end=end
    )
    held_conditions = [
        AttendanceSession.class_id == class_id,
        AttendanceSession.status == SESSION_HELD,
    ]
    held_conditions.extend(
        _date_range(AttendanceSession.date, start, end)
    )
    held = _count(db, AttendanceSession, held_conditions)
    summary = [
        {"label": "Aulas realizadas", "value": str(held), "hint": "Aulas que contam"},
        {"label": "Presenças", "value": str(summary_data["present"]), "hint": "Registros válidos"},
        {"label": "Faltas", "value": str(summary_data["absent"]), "hint": "Sem justificativa"},
        {
            "label": "Frequência",
            "value": summary_data["percent_text"],
            "hint": f"{summary_data['total']} registro(s)",
        },
    ]
    return tables, summary


def _report_frequencia_aluno(
    db: Session, filters: dict[str, Any], limit: int | None
) -> tuple[list[ReportTable], list[dict[str, str]]]:
    student_id = filters.get("student_id")
    if not student_id:
        raise DomainError("Selecione o aluno para gerar o relatório.")
    student = db.get(Student, student_id)
    if student is None:
        raise DomainError("O aluno selecionado não existe.")
    records, summary_data = attendance_service.student_history(
        db,
        student_id,
        class_id=filters.get("class_id"),
        start=filters.get("start"),
        end=filters.get("end"),
    )
    total = len(records)
    shown = records[:limit] if limit else records
    rows = [
        {
            "date": record.session.date,
            "course": record.session.class_group.course.name
            if record.session.class_group.course
            else "—",
            "class": record.session.class_group.name,
            "description": record.session.description or "—",
            "status": {"present": "Presente", "absent": "Falta", "justified": "Falta justificada"}.get(
                record.status, record.status
            ),
            "notes": record.notes or "—",
        }
        for record in shown
    ]
    tables = [
        ReportTable(
            f"Frequência · {student.name}",
            [
                ReportColumn("date", "Data", "date"),
                ReportColumn("course", "Curso", weight=1.2),
                ReportColumn("class", "Turma", weight=1.1),
                ReportColumn("description", "Conteúdo", weight=1.8),
                ReportColumn("status", "Situação"),
                ReportColumn("notes", "Observação", weight=1.5),
            ],
            rows,
            total_rows=total,
            limited=bool(limit and total > limit),
        )
    ]
    summary = [
        {"label": "Presenças", "value": str(summary_data["present"]), "hint": "Aulas com presença"},
        {"label": "Faltas", "value": str(summary_data["absent"]), "hint": "Sem justificativa"},
        {
            "label": "Justificadas",
            "value": str(summary_data["justified"]),
            "hint": "Separadas",
        },
        {
            "label": "Frequência",
            "value": summary_data["percent_text"],
            "hint": f"{summary_data['total']} registro(s)",
        },
    ]
    return tables, summary


BUILDERS: dict[
    str,
    Callable[
        [Session, dict[str, Any], int | None],
        tuple[list[ReportTable], list[dict[str, str]]],
    ],
] = {
    "alunos": _report_alunos,
    "responsaveis": _report_responsaveis,
    "professores": _report_professores,
    "cursos-turmas": _report_cursos_turmas,
    "matriculas": _report_matriculas,
    "historico-matriculas": _report_historico,
    "contas-receber": _report_contas_receber,
    "inadimplencia": _report_inadimplencia,
    "recebimentos": _report_recebimentos,
    "estornos": _report_estornos,
    "resumo-financeiro": _report_resumo_financeiro,
    "frequencia-turma": _report_frequencia_turma,
    "frequencia-aluno": _report_frequencia_aluno,
}


def build_report(
    db: Session,
    definition: ReportDefinition,
    parsed: ParsedReportFilters,
    *,
    limit: int | None = PREVIEW_LIMIT,
) -> ReportResult:
    if parsed.errors:
        raise DomainError(next(iter(parsed.errors.values())))
    builder = BUILDERS.get(definition.slug)
    if builder is None:
        raise DomainError("Relatório não encontrado.")
    tables, summary = builder(db, parsed.values, limit)
    return ReportResult(
        definition=definition,
        tables=tables,
        summary=summary,
        filters_summary=parsed.summary,
        generated_at=datetime.now(SAO_PAULO),
        choices=parsed.choices,
    )
