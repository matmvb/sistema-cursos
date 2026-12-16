"""Dependências de formulário e tradução de erros de validação."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import Form
from pydantic import ValidationError

from app.models import (
    AttendanceSession,
    Course,
    CourseClass,
    Enrollment,
    Guardian,
    Student,
    Teacher,
)
from app.schemas.common import (
    format_cents_for_input,
    format_percent_from_bp,
    mask_to_weekdays,
)

MESSAGES = {
    "Field required": "Campo obrigatório.",
    "Input should be a valid integer": "Informe um número inteiro válido.",
    "Input should be a valid date": "Informe uma data válida.",
    "Input should be a valid time": "Informe um horário válido.",
    "Input should be a valid string": "Valor inválido.",
    "Input should be a valid list": "Selecione uma opção válida.",
}


def translate_error(error: dict[str, Any]) -> str:
    message = str(error.get("msg", "Valor inválido."))
    for prefix in ("Value error, ", "Assertion failed, "):
        if message.startswith(prefix):
            message = message[len(prefix) :]
    for fragment, translated in MESSAGES.items():
        if message.startswith(fragment):
            return translated
    return message


def form_errors(exc: ValidationError) -> dict[str, str]:
    errors: dict[str, str] = {}
    for error in exc.errors():
        location = error.get("loc") or ()
        field = str(location[0]) if location else "_form"
        errors.setdefault(field, translate_error(error))
    return errors


# --- Dependências: nomes e tipos dos campos de cada formulário -----------------


def guardian_payload(
    name: str = Form(""),
    cpf: str = Form(""),
    rg: str = Form(""),
    birth_date: str = Form(""),
    phone_primary: str = Form(""),
    phone_secondary: str = Form(""),
    whatsapp: str = Form(""),
    email: str = Form(""),
    cep: str = Form(""),
    street: str = Form(""),
    number: str = Form(""),
    complement: str = Form(""),
    district: str = Form(""),
    city: str = Form(""),
    state: str = Form(""),
    notes: str = Form(""),
) -> dict[str, Any]:
    return {
        "name": name,
        "cpf": cpf,
        "rg": rg,
        "birth_date": birth_date,
        "phone_primary": phone_primary,
        "phone_secondary": phone_secondary,
        "whatsapp": whatsapp,
        "email": email,
        "cep": cep,
        "street": street,
        "number": number,
        "complement": complement,
        "district": district,
        "city": city,
        "state": state,
        "notes": notes,
    }


def student_payload(
    name: str = Form(""),
    cpf: str = Form(""),
    birth_date: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    cep: str = Form(""),
    street: str = Form(""),
    number: str = Form(""),
    complement: str = Form(""),
    district: str = Form(""),
    city: str = Form(""),
    state: str = Form(""),
    notes: str = Form(""),
    guardian_ids: list[str] = Form(default=[]),
    financial_guardian_id: str = Form(""),
) -> dict[str, Any]:
    return {
        "name": name,
        "cpf": cpf,
        "birth_date": birth_date,
        "phone": phone,
        "email": email,
        "cep": cep,
        "street": street,
        "number": number,
        "complement": complement,
        "district": district,
        "city": city,
        "state": state,
        "notes": notes,
        "guardian_ids": guardian_ids,
        "financial_guardian_id": financial_guardian_id,
    }


def teacher_payload(
    name: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    notes: str = Form(""),
) -> dict[str, Any]:
    return {"name": name, "phone": phone, "email": email, "notes": notes}


def course_payload(
    name: str = Form(""),
    description: str = Form(""),
    workload_hours: str = Form(""),
    duration_months: str = Form(""),
    default_price_cents: str = Form(""),
) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "workload_hours": workload_hours,
        "duration_months": duration_months,
        "default_price_cents": default_price_cents,
    }


def class_payload(
    name: str = Form(""),
    course_id: str = Form(""),
    teacher_id: str = Form(""),
    weekdays: list[str] = Form(default=[]),
    start_time: str = Form(""),
    end_time: str = Form(""),
    start_date: str = Form(""),
    end_date: str = Form(""),
    capacity: str = Form(""),
    notes: str = Form(""),
) -> dict[str, Any]:
    return {
        "name": name,
        "course_id": course_id,
        "teacher_id": teacher_id,
        "weekdays": weekdays,
        "start_time": start_time,
        "end_time": end_time,
        "start_date": start_date,
        "end_date": end_date,
        "capacity": capacity,
        "notes": notes,
    }


def enrollment_payload(
    student_id: str = Form(""),
    course_id: str = Form(""),
    class_id: str = Form(""),
    enrollment_date: str = Form(""),
    start_date: str = Form(""),
    contracted_value_cents: str = Form(""),
    discount_type: str = Form("fixed"),
    discount_value: str = Form("0"),
    due_day: str = Form(""),
    override_justification: str = Form(""),
    notes: str = Form(""),
) -> dict[str, Any]:
    return {
        "student_id": student_id,
        "course_id": course_id,
        "class_id": class_id,
        "enrollment_date": enrollment_date,
        "start_date": start_date,
        "contracted_value_cents": contracted_value_cents,
        "discount_type": discount_type,
        "discount_value": discount_value,
        "due_day": due_day,
        "override_justification": override_justification,
        "notes": notes,
    }


def enrollment_edit_payload(
    start_date: str = Form(""),
    contracted_value_cents: str = Form(""),
    discount_type: str = Form("fixed"),
    discount_value: str = Form("0"),
    due_day: str = Form(""),
    notes: str = Form(""),
    justification: str = Form(""),
) -> dict[str, Any]:
    return {
        "start_date": start_date,
        "contracted_value_cents": contracted_value_cents,
        "discount_type": discount_type,
        "discount_value": discount_value,
        "due_day": due_day,
        "notes": notes,
        "justification": justification,
    }


def transfer_payload(
    class_id: str = Form(""),
    transfer_date: str = Form(""),
    justification: str = Form(""),
    override_justification: str = Form(""),
) -> dict[str, Any]:
    return {
        "class_id": class_id,
        "transfer_date": transfer_date,
        "justification": justification,
        "override_justification": override_justification,
    }


def status_payload(
    status: str = Form(""),
    justification: str = Form(""),
) -> dict[str, Any]:
    return {"status": status, "justification": justification}


def payment_payload(
    amount_cents: str = Form(""),
    payment_date: str = Form(""),
    method: str = Form(""),
    notes: str = Form(""),
) -> dict[str, Any]:
    return {
        "amount_cents": amount_cents,
        "payment_date": payment_date,
        "method": method,
        "notes": notes,
    }


def reversal_payload(reason: str = Form("")) -> dict[str, Any]:
    return {"reason": reason}


def receipt_cancel_payload(reason: str = Form("")) -> dict[str, Any]:
    return {"reason": reason}


def institution_payload(
    name: str = Form(""),
    document: str = Form(""),
    address: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
) -> dict[str, Any]:
    return {
        "name": name,
        "document": document,
        "address": address,
        "phone": phone,
        "email": email,
    }


def generation_payload(
    competence: str = Form(""),
    enrollment_ids: list[str] = Form(default=[]),
) -> dict[str, Any]:
    return {"competence": competence, "enrollment_ids": enrollment_ids}


def session_payload(
    class_id: str = Form(""),
    date: str = Form(""),
    start_time: str = Form(""),
    end_time: str = Form(""),
    description: str = Form(""),
    notes: str = Form(""),
    status: str = Form("scheduled"),
) -> dict[str, Any]:
    return {
        "class_id": class_id,
        "date": date,
        "start_time": start_time,
        "end_time": end_time,
        "description": description,
        "notes": notes,
        "status": status,
    }


def attendance_payload(
    student_ids: list[str] = Form(default=[]),
    statuses: list[str] = Form(default=[]),
    notes: list[str] = Form(default=[]),
    justification: str = Form(""),
) -> dict[str, Any]:
    return {
        "student_ids": student_ids,
        "statuses": statuses,
        "notes": notes,
        "justification": justification,
    }


# --- Valores iniciais para edição --------------------------------------------


def guardian_values(guardian: Guardian) -> dict[str, Any]:
    return {
        "name": guardian.name,
        "cpf": guardian.cpf or "",
        "rg": guardian.rg or "",
        "birth_date": guardian.birth_date.isoformat() if guardian.birth_date else "",
        "phone_primary": guardian.phone_primary or "",
        "phone_secondary": guardian.phone_secondary or "",
        "whatsapp": guardian.whatsapp or "",
        "email": guardian.email or "",
        "cep": guardian.cep or "",
        "street": guardian.street or "",
        "number": guardian.number or "",
        "complement": guardian.complement or "",
        "district": guardian.district or "",
        "city": guardian.city or "",
        "state": guardian.state or "",
        "notes": guardian.notes or "",
    }


def student_values(student: Student) -> dict[str, Any]:
    return {
        "name": student.name,
        "cpf": student.cpf or "",
        "birth_date": student.birth_date.isoformat(),
        "phone": student.phone or "",
        "email": student.email or "",
        "cep": student.cep or "",
        "street": student.street or "",
        "number": student.number or "",
        "complement": student.complement or "",
        "district": student.district or "",
        "city": student.city or "",
        "state": student.state or "",
        "notes": student.notes or "",
        "guardian_ids": [link.guardian_id for link in student.guardian_links],
        "financial_guardian_id": (
            student.financial_link.guardian_id if student.financial_link else ""
        ),
    }


def teacher_values(teacher: Teacher) -> dict[str, Any]:
    return {
        "name": teacher.name,
        "phone": teacher.phone or "",
        "email": teacher.email or "",
        "notes": teacher.notes or "",
    }


def course_values(course: Course) -> dict[str, Any]:
    return {
        "name": course.name,
        "description": course.description or "",
        "workload_hours": course.workload_hours if course.workload_hours is not None else "",
        "duration_months": (
            course.duration_months if course.duration_months is not None else ""
        ),
        "default_price_cents": format_cents_for_input(course.default_price_cents),
    }


def class_values(class_group: CourseClass) -> dict[str, Any]:
    return {
        "name": class_group.name,
        "course_id": class_group.course_id,
        "teacher_id": class_group.teacher_id or "",
        "weekdays": mask_to_weekdays(class_group.weekdays),
        "start_time": class_group.start_time.strftime("%H:%M"),
        "end_time": class_group.end_time.strftime("%H:%M"),
        "start_date": (
            class_group.start_date.isoformat() if class_group.start_date else ""
        ),
        "end_date": class_group.end_date.isoformat() if class_group.end_date else "",
        "capacity": class_group.capacity,
        "notes": class_group.notes or "",
    }


def enrollment_values(enrollment: Enrollment) -> dict[str, Any]:
    discount_value = (
        format_percent_from_bp(enrollment.discount_percent_bp)
        if enrollment.discount_type == "percent"
        else format_cents_for_input(enrollment.discount_cents)
    )
    return {
        "start_date": enrollment.start_date.isoformat(),
        "contracted_value_cents": format_cents_for_input(
            enrollment.contracted_value_cents
        ),
        "discount_type": enrollment.discount_type,
        "discount_value": discount_value,
        "due_day": enrollment.due_day,
        "notes": enrollment.notes or "",
        "justification": "",
    }


def transfer_values(enrollment: Enrollment, transfer_date: date) -> dict[str, Any]:
    return {
        "class_id": "",
        "transfer_date": transfer_date.isoformat(),
        "justification": "",
        "override_justification": "",
    }


def payment_defaults() -> dict[str, Any]:
    from app.core.finance import today_sao_paulo

    return {
        "amount_cents": "",
        "payment_date": today_sao_paulo().isoformat(),
        "method": "pix",
        "notes": "",
    }


def institution_values(values: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": values.get("name", ""),
        "document": values.get("document", ""),
        "address": values.get("address", ""),
        "phone": values.get("phone", ""),
        "email": values.get("email", ""),
    }

def session_values(session: AttendanceSession) -> dict[str, Any]:
    return {
        "class_id": session.class_id,
        "date": session.date.isoformat(),
        "start_time": session.start_time.strftime("%H:%M") if session.start_time else "",
        "end_time": session.end_time.strftime("%H:%M") if session.end_time else "",
        "description": session.description or "",
        "notes": session.notes or "",
        "status": session.status,
    }
