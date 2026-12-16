"""Testes funcionais dos relatórios da Etapa 7."""

from __future__ import annotations

from datetime import date

from app.core.reports import get_report
from app.database.session import get_session_factory
from app.models import Payment
from app.services import report_service
from tests.finance_helpers import generate_invoice, pay, reverse
from tests.registry_helpers import (
    change_enrollment_status,
    create_student,
    created_id,
    csrf,
    post_action,
)
from tests.report_helpers import (
    add_student,
    competence_label,
    future_competence,
    make_context,
    past_competence,
)


def build(slug: str, params: dict[str, str] | None = None):
    with get_session_factory()() as session:
        definition = get_report(slug)
        parsed = report_service.parse_filters(session, definition, params or {})
        assert not parsed.errors, parsed.errors
        return report_service.build_report(session, definition, parsed, limit=None)


def test_reports_home_and_filters(admin_client):
    ctx = make_context(admin_client, "A")
    inactive_id = created_id(
        create_student(
            admin_client,
            [ctx["guardian_id"]],
            name="Aluno Inativo",
            cpf="",
            email="inativo@example.com",
        )
    )
    assert post_action(admin_client, f"/alunos/{inactive_id}/inativar").status_code == 303

    result = build("alunos")
    assert result.tables[0].total_rows == 2
    names = {row["name"] for row in result.tables[0].rows}
    assert names == {"Aluno A", "Aluno Inativo"}
    assert result.summary[0]["value"] == "2"

    active = build("alunos", {"status": "active"})
    assert {row["name"] for row in active.tables[0].rows} == {"Aluno A"}

    by_course = build("alunos", {"course_id": str(ctx["course_id"])})
    assert {row["name"] for row in by_course.tables[0].rows} == {"Aluno A"}

    search = build("alunos", {"q": "Inativo"})
    assert {row["name"] for row in search.tables[0].rows} == {"Aluno Inativo"}

    page = admin_client.get("/relatorios/alunos?status=active")
    assert page.status_code == 200
    assert "Aluno A" in page.text
    assert "Aluno Inativo" not in page.text


def test_responsaveis_report_marks_financial_and_links_students(admin_client):
    ctx = make_context(admin_client, "B")
    result = build("responsaveis")
    row = result.tables[0].rows[0]
    assert row["name"] == "Responsável B"
    assert "Aluno B (financeiro)" in row["students"]
    assert result.summary[0]["value"] == "1"

    filtered = build("responsaveis", {"student_id": str(ctx["student_id"])})
    assert filtered.tables[0].rows[0]["name"] == "Responsável B"


def test_professores_report_lists_classes(admin_client):
    ctx = make_context(admin_client, "C")
    result = build("professores")
    row = result.tables[0].rows[0]
    assert row["name"] == "Professor C"
    assert row["class_count"] == 1
    assert "Turma C (Curso C)" in row["classes"]

    filtered = build("professores", {"course_id": str(ctx["course_id"])})
    assert filtered.tables[0].rows[0]["name"] == "Professor C"
    empty = build("professores", {"q": "inexistente"})
    assert empty.tables[0].rows == []


def test_cursos_turmas_report_shows_capacity_and_vacancies(admin_client):
    ctx = make_context(admin_client, "D", capacity="10")
    result = build("cursos-turmas")
    courses, classes = result.tables
    assert courses.rows[0]["name"] == "Curso D"
    assert courses.rows[0]["classes"] == 1
    assert courses.rows[0]["enrollments"] == 1
    assert courses.totals["classes"] == 1
    assert classes.rows[0]["name"] == "Turma D"
    assert classes.rows[0]["teacher"] == "Professor D"
    assert classes.rows[0]["capacity"] == 10
    assert classes.rows[0]["enrollments"] == 1
    assert classes.rows[0]["available"] == 9

    filtered = build("cursos-turmas", {"course_id": str(ctx["course_id"])})
    assert filtered.tables[0].total_rows == 1


def test_matriculas_report_filters_and_totals(admin_client):
    first = make_context(admin_client, "E")
    second = make_context(admin_client, "F", contracted="450,00")
    assert change_enrollment_status(
        admin_client, second["enrollment_id"], "completed", "Conclusão"
    ).status_code == 303

    result = build("matriculas")
    assert result.tables[0].total_rows == 2
    assert result.tables[0].totals["contracted"] == 75000
    assert result.tables[0].totals["final"] == 75000
    by_student = {row["student"]: row for row in result.tables[0].rows}
    assert by_student["Aluno F"]["end_date"] is not None

    active = build("matriculas", {"status": "active"})
    assert {row["student"] for row in active.tables[0].rows} == {"Aluno E"}

    completed = build("matriculas", {"status": "completed"})
    assert {row["student"] for row in completed.tables[0].rows} == {"Aluno F"}

    in_period = build(
        "matriculas", {"start": "2026-01-01", "end": "2026-01-31"}
    )
    assert in_period.tables[0].total_rows == 2
    outside = build(
        "matriculas", {"start": "2027-01-01", "end": "2027-01-31"}
    )
    assert outside.tables[0].total_rows == 0

    filtered = build(
        "matriculas",
        {
            "course_id": str(first["course_id"]),
            "class_id": str(first["class_id"]),
        },
    )
    assert filtered.tables[0].total_rows == 1


def test_historico_report_and_source_filter(admin_client):
    ctx = make_context(admin_client, "G")
    assert change_enrollment_status(
        admin_client, ctx["enrollment_id"], "suspended", "Afastamento médico"
    ).status_code == 303
    assert change_enrollment_status(
        admin_client, ctx["enrollment_id"], "active", "Retorno autorizado"
    ).status_code == 303

    result = build("historico-matriculas")
    rows = result.tables[0].rows
    assert len(rows) >= 3
    assert any(row["source"] == "Mudança de situação" for row in rows)
    assert any("Suspensa" in row["status_change"] for row in rows)
    assert any(row["justification"] == "Afastamento médico" for row in rows)
    assert result.summary[0]["value"] == str(len(rows))

    transfers = build("historico-matriculas", {"source": "transfer"})
    assert transfers.tables[0].rows == []

    status_only = build("historico-matriculas", {"source": "status"})
    assert len(status_only.tables[0].rows) == 2

    today = date.today().isoformat()
    filtered = build(
        "historico-matriculas", {"start": today, "end": today}
    )
    assert filtered.tables[0].total_rows == len(rows)


def test_contas_receber_statuses_and_partial_overdue(admin_client):
    ctx = make_context(admin_client, "H")
    overdue_id = generate_invoice(admin_client, ctx["enrollment_id"], past_competence())
    generate_invoice(
        admin_client, ctx["enrollment_id"], future_competence(1)
    )
    partial_id = generate_invoice(
        admin_client, ctx["enrollment_id"], future_competence(2)
    )
    paid_id = generate_invoice(
        admin_client, ctx["enrollment_id"], future_competence(3)
    )

    assert pay(admin_client, overdue_id, "100,00", date.today().isoformat()).status_code == 303
    assert pay(admin_client, partial_id, "100,00", date.today().isoformat()).status_code == 303
    assert pay(admin_client, paid_id, "300,00", date.today().isoformat()).status_code == 303

    result = build("contas-receber")
    rows = {row["competence"]: row for row in result.tables[0].rows}
    assert rows[competence_label(past_competence())]["status"] == "Vencida"
    assert rows[competence_label(past_competence())]["paid"] == 10000
    assert rows[competence_label(past_competence())]["balance"] == 20000
    assert rows[competence_label(future_competence(1))]["status"] == "Pendente"
    assert rows[competence_label(future_competence(2))]["status"] == "Parcial"
    assert rows[competence_label(future_competence(3))]["status"] == "Paga"
    assert result.tables[0].totals["total"] == 120000
    assert result.tables[0].totals["paid"] == 50000
    assert result.tables[0].totals["balance"] == 70000

    overdue = build("contas-receber", {"status": "overdue"})
    assert overdue.tables[0].total_rows == 1
    assert overdue.tables[0].rows[0]["status"] == "Vencida"

    partial = build("contas-receber", {"status": "partial"})
    assert partial.tables[0].total_rows == 1
    assert partial.tables[0].rows[0]["status"] == "Parcial"

    by_competence = build(
        "contas-receber",
        {
            "competence_start": future_competence(1),
            "competence_end": future_competence(2),
        },
    )
    assert by_competence.tables[0].total_rows == 2


def test_inadimplencia_report_consolidates_open_balances(admin_client):
    ctx = make_context(admin_client, "I")
    other = add_student(admin_client, ctx, "I2")
    first_invoice = generate_invoice(
        admin_client, ctx["enrollment_id"], past_competence()
    )
    generate_invoice(
        admin_client, other["enrollment_id"], past_competence()
    )
    assert pay(admin_client, first_invoice, "100,00", date.today().isoformat()).status_code == 303

    result = build("inadimplencia")
    assert result.tables[0].total_rows == 2
    balances = {row["student"]: row["balance"] for row in result.tables[0].rows}
    assert balances == {"Aluno I": 20000, "Aluno I2": 30000}
    assert result.tables[0].totals["balance"] == 50000
    assert all(row["guardian"].startswith("Responsável I") for row in result.tables[0].rows)
    assert all(row["days_late"] > 0 for row in result.tables[0].rows)

    filtered = build(
        "inadimplencia",
        {
            "competence_start": past_competence(),
            "competence_end": past_competence(),
        },
    )
    assert filtered.tables[0].total_rows == 2


def test_recebimentos_and_estornos_reports(admin_client):
    ctx = make_context(admin_client, "J")
    invoice_id = generate_invoice(
        admin_client, ctx["enrollment_id"], future_competence(1)
    )
    assert pay(admin_client, invoice_id, "100,00", date.today().isoformat(), "pix").status_code == 303
    assert pay(admin_client, invoice_id, "200,00", date.today().isoformat(), "cash").status_code == 303

    with get_session_factory()() as session:
        payments = (
            session.query(Payment)
            .filter(Payment.invoice_id == invoice_id)
            .order_by(Payment.id)
            .all()
        )
        second_payment = payments[1].id
    assert reverse(admin_client, second_payment, "Estorno para teste").status_code == 303

    receipts = build("recebimentos")
    assert receipts.tables[0].total_rows == 2
    statuses = [row["status"] for row in receipts.tables[0].rows]
    assert "Recebido" in statuses
    assert "Estornado" in statuses
    assert any("Recibo" in row["receipt"] for row in receipts.tables[0].rows)
    assert receipts.tables[0].totals["amount"] == 30000
    assert receipts.tables[0].totals["net"] == 10000

    pix_only = build("recebimentos", {"method": "pix"})
    assert pix_only.tables[0].total_rows == 1
    assert pix_only.tables[0].rows[0]["amount"] == 10000

    today = date.today().isoformat()
    by_date = build("recebimentos", {"start": today, "end": today})
    assert by_date.tables[0].total_rows == 2

    reversals = build("estornos")
    assert reversals.tables[0].total_rows == 1
    row = reversals.tables[0].rows[0]
    assert row["amount"] == 20000
    assert row["reason"] == "Estorno para teste"
    assert "Recibo" in row["receipt"]
    assert reversals.tables[0].totals["amount"] == 20000

    by_date = build("estornos", {"start": today, "end": today})
    assert by_date.tables[0].total_rows == 1
    empty = build("estornos", {"start": "2020-01-01", "end": "2020-01-31"})
    assert empty.tables[0].rows == []


def test_resumo_financeiro_indicators_by_competence(admin_client):
    ctx = make_context(admin_client, "K")
    past = past_competence()
    future = future_competence(1)
    overdue_id = generate_invoice(admin_client, ctx["enrollment_id"], past)
    paid_id = generate_invoice(admin_client, ctx["enrollment_id"], future)
    assert pay(admin_client, overdue_id, "100,00", date.today().isoformat()).status_code == 303
    assert pay(admin_client, paid_id, "300,00", date.today().isoformat()).status_code == 303

    result = build("resumo-financeiro")
    rows = {row["competence"]: row for row in result.tables[0].rows}
    past_row = rows[competence_label(past)]
    assert past_row["charged"] == 30000
    assert past_row["received"] == 10000
    assert past_row["overdue"] == 20000
    future_row = rows[competence_label(future)]
    assert future_row["charged"] == 30000
    assert future_row["received"] == 30000
    assert future_row["due"] == 0
    assert result.tables[0].totals["charged"] == 60000
    assert result.tables[0].totals["received"] == 40000
    assert result.tables[0].totals["net"] == 40000
    assert result.tables[0].totals["overdue"] == 20000

    page = admin_client.get("/relatorios/resumo-financeiro")
    assert page.status_code == 200
    assert "Recebido líquido" in page.text
    assert "Vencido" in page.text


def test_frequencia_turma_report_respects_formula_and_cancelled_lessons(admin_client):
    from tests.attendance_helpers import create_lesson, save_attendance

    ctx = make_context(admin_client, "L")
    other = add_student(admin_client, ctx, "L2")

    def lesson(day: str):
        response = create_lesson(admin_client, ctx["class_id"], day)
        assert response.status_code == 303
        return int(response.headers["location"].rsplit("/", 1)[1])

    first = lesson("2026-06-01")
    second = lesson("2026-06-02")
    third = lesson("2026-06-03")
    cancelled = lesson("2026-06-04")

    entries = {
        first: [("present", ctx["student_id"]), ("present", other["student_id"])],
        second: [("absent", ctx["student_id"]), ("present", other["student_id"])],
        third: [("justified", ctx["student_id"]), ("absent", other["student_id"])],
        cancelled: [("present", ctx["student_id"]), ("present", other["student_id"])],
    }
    for session_id, values in entries.items():
        assert save_attendance(
            admin_client,
            session_id,
            [
                {"student_id": student_id, "status": status, "notes": ""}
                for status, student_id in values
            ],
        ).status_code == 303

    assert admin_client.post(
        f"/frequencia/aulas/{cancelled}/cancelar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=False,
    ).status_code == 303

    result = build(
        "frequencia-turma",
        {
            "class_id": str(ctx["class_id"]),
            "start": "2026-06-01",
            "end": "2026-06-30",
        },
    )
    rows = {row["student"]: row for row in result.tables[0].rows}
    assert rows["Aluno L"]["present"] == 1
    assert rows["Aluno L"]["absent"] == 1
    assert rows["Aluno L"]["justified"] == 1
    assert rows["Aluno L"]["total"] == 3
    assert str(rows["Aluno L"]["percent"]) == "33.3"
    assert rows["Aluno L2"]["present"] == 2
    assert rows["Aluno L2"]["absent"] == 1
    assert rows["Aluno L2"]["total"] == 3
    assert str(rows["Aluno L2"]["percent"]) == "66.7"
    assert result.tables[0].totals["total"] == 6
    assert result.summary[0]["value"] == "3"

    page = admin_client.get(
        f"/relatorios/frequencia-turma?class_id={ctx['class_id']}"
        "&start=2026-06-01&end=2026-06-30"
    )
    assert page.status_code == 200
    assert "33,3%" in page.text
    assert "66,7%" in page.text


def test_frequencia_aluno_report_history_and_percentage(admin_client):
    from tests.attendance_helpers import create_lesson, save_attendance

    ctx = make_context(admin_client, "M")
    lessons = []
    for day in ("2026-07-01", "2026-07-02", "2026-07-03"):
        response = create_lesson(admin_client, ctx["class_id"], day)
        lessons.append(int(response.headers["location"].rsplit("/", 1)[1]))
    assert save_attendance(
        admin_client,
        lessons[0],
        [{"student_id": ctx["student_id"], "status": "present", "notes": "Participou"}],
    ).status_code == 303
    assert save_attendance(
        admin_client,
        lessons[1],
        [{"student_id": ctx["student_id"], "status": "justified", "notes": "Atestado"}],
    ).status_code == 303
    assert save_attendance(
        admin_client,
        lessons[2],
        [{"student_id": ctx["student_id"], "status": "absent", "notes": ""}],
    ).status_code == 303

    result = build(
        "frequencia-aluno",
        {"student_id": str(ctx["student_id"]), "start": "2026-07-01", "end": "2026-07-31"},
    )
    assert result.tables[0].total_rows == 3
    assert result.summary[0]["value"] == "1"
    assert result.summary[1]["value"] == "1"
    assert result.summary[2]["value"] == "1"
    assert result.summary[3]["value"] == "33,3%"
    statuses = {row["status"] for row in result.tables[0].rows}
    assert statuses == {"Presente", "Falta", "Falta justificada"}

    page = admin_client.get(
        f"/relatorios/frequencia-aluno?student_id={ctx['student_id']}"
    )
    assert page.status_code == 200
    assert "33,3%" in page.text
    assert "Atestado" in page.text


def test_invalid_filters_return_friendly_400(admin_client):
    ctx = make_context(admin_client, "N")
    cases = [
        ("/relatorios/matriculas?start=2026-12-31&end=2026-01-01", "data inicial"),
        (
            "/relatorios/contas-receber?competence_start=2027-12&competence_end=2027-01",
            "competência inicial",
        ),
        ("/relatorios/frequencia-turma", "selecione turma"),
        ("/relatorios/frequencia-aluno", "selecione aluno"),
        ("/relatorios/alunos?course_id=999999", "opção válida"),
        ("/relatorios/alunos?q=" + "x" * 200, "150 caracteres"),
    ]
    for path, message in cases:
        response = admin_client.get(path)
        assert response.status_code == 400
        assert message.lower() in response.text.lower()

    # Filtros válidos continuam funcionando no mesmo relatório.
    assert admin_client.get(
        f"/relatorios/frequencia-turma?class_id={ctx['class_id']}"
    ).status_code == 200
