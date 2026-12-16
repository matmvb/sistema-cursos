"""Testes de PDF, Excel, volume e somente leitura dos relatórios."""

from __future__ import annotations

import io
from datetime import date, datetime

from openpyxl import load_workbook
from pypdf import PdfReader

from app.core.reports import REPORTS
from app.database.session import get_session_factory
from app.models import (
    AttendanceRecord,
    AttendanceSession,
    AuditLog,
    Course,
    CourseClass,
    Enrollment,
    EnrollmentHistory,
    Invoice,
    Payment,
    PaymentReversal,
    Receipt,
    Student,
)
from tests.attendance_helpers import create_lesson, save_attendance
from tests.finance_helpers import generate_invoice, pay, reverse
from tests.report_helpers import future_competence, make_context, past_competence


def _report_query(slug: str, ctx: dict) -> str:
    if slug == "frequencia-turma":
        return f"?class_id={ctx['class_id']}"
    if slug == "frequencia-aluno":
        return f"?student_id={ctx['student_id']}"
    return ""


def _rich_context(client) -> dict:
    ctx = make_context(client, "X", contracted="300,00")
    overdue = generate_invoice(client, ctx["enrollment_id"], past_competence())
    paid = generate_invoice(client, ctx["enrollment_id"], future_competence(1))
    assert pay(client, overdue, "100,00", date.today().isoformat(), "pix").status_code == 303
    assert pay(client, paid, "300,00", date.today().isoformat(), "cash").status_code == 303
    with get_session_factory()() as session:
        first_payment = (
            session.query(Payment)
            .filter(Payment.invoice_id == overdue)
            .one()
            .id
        )
    assert reverse(client, first_payment, "Estorno de teste").status_code == 303
    response = create_lesson(client, ctx["class_id"], "2026-06-01")
    lesson_id = int(response.headers["location"].rsplit("/", 1)[1])
    assert save_attendance(
        client,
        lesson_id,
        [{"student_id": ctx["student_id"], "status": "present", "notes": "Aula teste"}],
    ).status_code == 303
    return ctx


def test_pdf_and_excel_exports_for_every_report(admin_client):
    ctx = _rich_context(admin_client)
    for definition in REPORTS:
        query = _report_query(definition.slug, ctx)
        pdf = admin_client.get(f"/relatorios/{definition.slug}/pdf{query}")
        assert pdf.status_code == 200, definition.slug
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF")
        assert f"relatorio-{definition.slug}-" in pdf.headers["content-disposition"]
        assert "path" not in pdf.headers["content-disposition"].lower()
        reader = PdfReader(io.BytesIO(pdf.content))
        assert len(reader.pages) >= 1
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        assert "Relatório" in text
        assert "Gerado em" in text
        assert "Página 1" in text
        assert definition.title in text

        xlsx = admin_client.get(f"/relatorios/{definition.slug}/xlsx{query}")
        assert xlsx.status_code == 200, definition.slug
        assert xlsx.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.spreadsheetml"
        )
        assert f"relatorio-{definition.slug}-" in xlsx.headers["content-disposition"]
        workbook = load_workbook(io.BytesIO(xlsx.content))
        assert "Resumo" in workbook.sheetnames
        data_sheet = workbook[workbook.sheetnames[0]]
        assert data_sheet["A1"].value
        assert data_sheet.freeze_panes == "A2"
        if data_sheet.max_row > 1:
            assert data_sheet.auto_filter.ref is not None


def test_excel_preserves_types_and_number_formats(admin_client):
    ctx = _rich_context(admin_client)
    response = admin_client.get("/relatorios/contas-receber/xlsx")
    workbook = load_workbook(io.BytesIO(response.content))
    sheet = workbook["Contas a receber"]
    headers = [cell.value for cell in sheet[1]]
    total_column = headers.index("Total") + 1
    due_column = headers.index("Vencimento") + 1
    money_cell = sheet.cell(row=2, column=total_column)
    date_cell = sheet.cell(row=2, column=due_column)
    assert isinstance(money_cell.value, (int, float))
    assert "R$" in money_cell.number_format
    assert isinstance(date_cell.value, (date, datetime))
    assert "DD/MM/YYYY" in date_cell.number_format

    response = admin_client.get(
        f"/relatorios/frequencia-turma/xlsx?class_id={ctx['class_id']}"
    )
    workbook = load_workbook(io.BytesIO(response.content))
    sheet = workbook[workbook.sheetnames[0]]
    headers = [cell.value for cell in sheet[1]]
    percent_column = headers.index("Frequência") + 1
    percent_cell = sheet.cell(row=2, column=percent_column)
    assert isinstance(percent_cell.value, (int, float))
    assert "%" in percent_cell.number_format


def test_large_volume_preview_limit_and_complete_export(admin_client):
    ctx = make_context(admin_client, "V")
    with get_session_factory()() as session:
        course = session.get(Course, ctx["course_id"])
        class_group = session.get(CourseClass, ctx["class_id"])
        assert course is not None and class_group is not None
        for index in range(205):
            student = Student(
                name=f"Aluno Volume {index:03d}",
                birth_date=date(2012, 1, 10),
                active=True,
            )
            session.add(student)
            session.flush()
            session.add(
                Enrollment(
                    student_id=student.id,
                    course_id=course.id,
                    class_id=class_group.id,
                    enrollment_date=date(2026, 1, 10),
                    start_date=date(2026, 1, 10),
                    contracted_value_cents=30000,
                    discount_type="fixed",
                    discount_percent_bp=None,
                    discount_cents=0,
                    final_value_cents=30000,
                    due_day=10,
                    status="active",
                )
            )
        session.commit()

    preview = admin_client.get("/relatorios/alunos")
    assert preview.status_code == 200
    assert "prévia limitada a 200" in preview.text
    assert "206 registro(s)" in preview.text

    xlsx = admin_client.get("/relatorios/alunos/xlsx")
    workbook = load_workbook(io.BytesIO(xlsx.content))
    sheet = workbook["Alunos"]
    assert sheet.max_row == 207  # cabeçalho + 206 registros
    names = [sheet.cell(row=row, column=1).value for row in range(2, sheet.max_row + 1)]
    assert "Aluno V" in names
    assert all(name is not None for name in names)
    assert "Aluno Volume 204" in names

    pdf = admin_client.get("/relatorios/alunos/pdf")
    reader = PdfReader(io.BytesIO(pdf.content))
    assert len(reader.pages) > 2
    second_page = reader.pages[1].extract_text() or ""
    assert "Aluno" in second_page
    assert "CPF" in second_page


def test_report_generation_does_not_modify_data(admin_client):
    ctx = _rich_context(admin_client)
    models = [
        Student,
        Enrollment,
        EnrollmentHistory,
        Invoice,
        Payment,
        PaymentReversal,
        Receipt,
        AttendanceSession,
        AttendanceRecord,
        AuditLog,
    ]

    def snapshot() -> dict:
        with get_session_factory()() as session:
            counts = {model.__name__: session.query(model).count() for model in models}
            invoice_total = session.query(Invoice).with_entities(
                Invoice.total_cents
            ).all()
            payment_total = session.query(Payment).with_entities(
                Payment.amount_cents
            ).all()
        return {
            "counts": counts,
            "invoices": sorted(value for (value,) in invoice_total),
            "payments": sorted(value for (value,) in payment_total),
        }

    before = snapshot()
    for definition in REPORTS:
        query = _report_query(definition.slug, ctx)
        assert admin_client.get(f"/relatorios/{definition.slug}{query}").status_code == 200
        assert admin_client.get(f"/relatorios/{definition.slug}/pdf{query}").status_code == 200
        assert admin_client.get(f"/relatorios/{definition.slug}/xlsx{query}").status_code == 200
    after = snapshot()
    assert after == before
