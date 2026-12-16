"""Catálogo de relatórios: metadados, filtros e categorias."""

from __future__ import annotations

from dataclasses import dataclass

REPORT_CATEGORIES = (
    (
        "administrativo",
        "Administrativos",
        "Alunos, responsáveis, professores, cursos e turmas.",
    ),
    (
        "matriculas",
        "Matrículas",
        "Matrículas atuais e histórico de alterações.",
    ),
    (
        "financeiro",
        "Financeiros",
        "Cobranças, inadimplência, recebimentos, estornos e resumo.",
    ),
    (
        "academico",
        "Acadêmicos",
        "Frequência por turma e histórico individual.",
    ),
)

CATEGORY_LABELS = {slug: label for slug, label, _ in REPORT_CATEGORIES}


@dataclass(frozen=True)
class FilterSpec:
    """Campo de filtro exibido e validado pelo servidor."""

    name: str
    label: str
    kind: str = "text"  # text | date | competence | select
    choices: str | None = None
    placeholder: str = ""
    required: bool = False
    wide: bool = False


@dataclass(frozen=True)
class ReportDefinition:
    slug: str
    title: str
    category: str
    description: str
    filters: tuple[FilterSpec, ...] = ()


Q = FilterSpec("q", "Buscar", "text", placeholder="Nome, CPF ou e-mail", wide=True)
STATUS_PERSON = FilterSpec(
    "status", "Situação", "select", choices="person_status"
)
STATUS_ENROLLMENT = FilterSpec(
    "status", "Situação", "select", choices="enrollment_status"
)
STATUS_INVOICE = FilterSpec(
    "status", "Situação", "select", choices="invoice_status"
)
STATUS_CLASS = FilterSpec("status", "Situação da turma", "select", choices="class_status")
COURSE = FilterSpec("course_id", "Curso", "select", choices="courses")
CLASS = FilterSpec("class_id", "Turma", "select", choices="classes")
STUDENT = FilterSpec("student_id", "Aluno", "select", choices="students")
TEACHER = FilterSpec("course_id", "Curso", "select", choices="courses")
START = FilterSpec("start", "De", "date")
END = FilterSpec("end", "Até", "date")
COMPETENCE_START = FilterSpec("competence_start", "Competência inicial", "competence")
COMPETENCE_END = FilterSpec("competence_end", "Competência final", "competence")


REPORTS: tuple[ReportDefinition, ...] = (
    ReportDefinition(
        "alunos",
        "Alunos",
        "administrativo",
        "Relação de alunos com dados cadastrais, situação e responsável.",
        (Q, STATUS_PERSON, COURSE, CLASS),
    ),
    ReportDefinition(
        "responsaveis",
        "Responsáveis",
        "administrativo",
        "Responsáveis cadastrados, alunos vinculados e marcação financeira.",
        (Q, STATUS_PERSON, STUDENT),
    ),
    ReportDefinition(
        "professores",
        "Professores",
        "administrativo",
        "Professores, situação cadastral e turmas associadas.",
        (Q, STATUS_PERSON, TEACHER),
    ),
    ReportDefinition(
        "cursos-turmas",
        "Cursos e turmas",
        "administrativo",
        "Cursos, turmas por curso, horários, capacidade e ocupação.",
        (COURSE, STATUS_CLASS),
    ),
    ReportDefinition(
        "matriculas",
        "Matrículas",
        "matriculas",
        "Matrículas por curso, turma, situação e período de início.",
        (Q, COURSE, CLASS, STATUS_ENROLLMENT, START, END),
    ),
    ReportDefinition(
        "historico-matriculas",
        "Histórico de matrículas",
        "matriculas",
        "Criações, alterações, transferências e mudanças de situação.",
        (
            Q,
            COURSE,
            CLASS,
            FilterSpec("source", "Tipo", "select", choices="history_source"),
            START,
            END,
        ),
    ),
    ReportDefinition(
        "contas-receber",
        "Contas a receber",
        "financeiro",
        "Cobranças por competência, vencimento, valores e situação.",
        (
            Q,
            COMPETENCE_START,
            COMPETENCE_END,
            STATUS_INVOICE,
            COURSE,
            CLASS,
        ),
    ),
    ReportDefinition(
        "inadimplencia",
        "Inadimplência",
        "financeiro",
        "Cobranças vencidas com saldo em aberto e responsável financeiro.",
        (
            Q,
            COMPETENCE_START,
            COMPETENCE_END,
            FilterSpec("start", "Vencimento de", "date"),
            FilterSpec("end", "Vencimento até", "date"),
            COURSE,
            CLASS,
        ),
    ),
    ReportDefinition(
        "recebimentos",
        "Recebimentos",
        "financeiro",
        "Pagamentos registrados, valores, meios e recibos.",
        (
            Q,
            FilterSpec("start", "Pagamento de", "date"),
            FilterSpec("end", "Pagamento até", "date"),
            FilterSpec("method", "Meio de pagamento", "select", choices="payment_method"),
            COURSE,
            CLASS,
        ),
    ),
    ReportDefinition(
        "estornos",
        "Estornos",
        "financeiro",
        "Estornos de pagamentos com motivo, valor e recibo relacionado.",
        (
            Q,
            FilterSpec("start", "Estorno de", "date"),
            FilterSpec("end", "Estorno até", "date"),
            COURSE,
            CLASS,
        ),
    ),
    ReportDefinition(
        "resumo-financeiro",
        "Resumo financeiro",
        "financeiro",
        "Totais cobrados, recebidos, estornados, a vencer e vencidos.",
        (COMPETENCE_START, COMPETENCE_END, START, END, COURSE, CLASS),
    ),
    ReportDefinition(
        "frequencia-turma",
        "Frequência por turma",
        "academico",
        "Presenças, faltas e percentual dos alunos de uma turma.",
        (
            FilterSpec("class_id", "Turma", "select", choices="classes", required=True),
            START,
            END,
        ),
    ),
    ReportDefinition(
        "frequencia-aluno",
        "Frequência individual",
        "academico",
        "Histórico de aulas e percentual de frequência de um aluno.",
        (
            FilterSpec(
                "student_id", "Aluno", "select", choices="students", required=True
            ),
            CLASS,
            START,
            END,
        ),
    ),
)

REPORT_BY_SLUG = {report.slug: report for report in REPORTS}


def get_report(slug: str) -> ReportDefinition | None:
    return REPORT_BY_SLUG.get(slug)


def reports_by_category() -> list[tuple[str, str, str, list[ReportDefinition]]]:
    grouped: list[tuple[str, str, str, list[ReportDefinition]]] = []
    for slug, label, description in REPORT_CATEGORIES:
        grouped.append(
            (
                slug,
                label,
                description,
                [report for report in REPORTS if report.category == slug],
            )
        )
    return grouped
