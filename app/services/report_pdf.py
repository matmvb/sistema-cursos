"""Geração de PDF dos relatórios com ReportLab."""

from __future__ import annotations

import html
import io
from decimal import Decimal
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.core.formatting import (
    format_cents_brl,
    format_date_br,
    format_datetime_br,
    format_percent_value,
)
from app.services.report_service import ReportColumn, ReportResult, ReportTable

PAGE_WIDTH, PAGE_HEIGHT = landscape(A4)
LEFT = 14 * mm
RIGHT = 14 * mm
TOP = 22 * mm
BOTTOM = 18 * mm
CONTENT_WIDTH = PAGE_WIDTH - LEFT - RIGHT


def _escape(value: Any) -> str:
    text = "" if value is None else str(value)
    return html.escape(text).replace("\n", "<br/>")


def _display(value: Any, column: ReportColumn) -> str:
    if value is None or value == "":
        return "—"
    if column.kind == "money":
        return format_cents_brl(int(value))
    if column.kind == "date":
        return format_date_br(value)
    if column.kind == "datetime":
        return format_datetime_br(value)
    if column.kind == "percent":
        return format_percent_value(Decimal(value))
    if column.kind == "int":
        return str(int(value))
    return str(value)


def _cell_style(name: str, *, bold: bool = False, size: float = 7.8) -> ParagraphStyle:
    styles = getSampleStyleSheet()
    return ParagraphStyle(
        name,
        parent=styles["Normal"],
        fontName="Helvetica-Bold" if bold else "Helvetica",
        fontSize=size,
        leading=size + 2.2,
        textColor=colors.HexColor("#111827"),
    )


def _column_widths(columns: list[ReportColumn]) -> list[float]:
    weights = [max(0.35, float(column.weight or 1)) for column in columns]
    total = sum(weights)
    return [CONTENT_WIDTH * weight / total for weight in weights]


def _table_flowable(table: ReportTable, *, body_size: float) -> Table:
    header_style = _cell_style("ReportHeader", bold=True, size=body_size)
    body_style = _cell_style("ReportBody", size=body_size)
    header = [Paragraph(_escape(column.label), header_style) for column in table.columns]
    data: list[list[Any]] = [header]
    for row in table.rows:
        data.append(
            [
                Paragraph(_escape(_display(row.get(column.key), column)), body_style)
                for column in table.columns
            ]
        )
    totals = table.totals
    if totals:
        total_row = []
        for index, column in enumerate(table.columns):
            if index == 0:
                value = totals.get("_label", "Total")
            else:
                value = totals.get(column.key)
                if value is None:
                    value = ""
                else:
                    value = _display(value, column)
            total_row.append(Paragraph(_escape(value), header_style))
        data.append(total_row)

    flowable = Table(
        data,
        colWidths=_column_widths(table.columns),
        repeatRows=1,
        hAlign="LEFT",
    )
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), body_size),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for index, column in enumerate(table.columns):
        if column.align == "right":
            style.append(("ALIGN", (index, 1), (index, -1), "RIGHT"))
    if totals:
        style.extend(
            [
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e2e8f0")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.HexColor("#64748b")),
            ]
        )
    flowable.setStyle(TableStyle(style))
    return flowable


def _summary_flowable(result: ReportResult) -> Table:
    label_style = _cell_style("SummaryLabel", size=8.2)
    value_style = _cell_style("SummaryValue", bold=True, size=10)
    cells: list[list[Any]] = []
    pairs = result.summary
    for index in range(0, len(pairs), 2):
        row: list[Any] = []
        for pair in pairs[index : index + 2]:
            row.append(Paragraph(_escape(pair["label"]), label_style))
            row.append(Paragraph(_escape(pair["value"]), value_style))
        while len(row) < 4:
            row.append("")
        cells.append(row)
    if not cells:
        return Spacer(1, 1)
    table = Table(
        cells,
        colWidths=[52 * mm, 42 * mm, 52 * mm, 42 * mm],
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return table


def build_report_pdf(result: ReportResult, institution: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    title = f"Relatório de {result.definition.title}"
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=LEFT,
        rightMargin=RIGHT,
        topMargin=TOP,
        bottomMargin=BOTTOM,
        title=title,
        author=institution.get("name") or "Sistema de Gestão de Cursos",
    )
    styles = getSampleStyleSheet()
    institution_style = ParagraphStyle(
        "Institution",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#111827"),
    )
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#1e3a8a"),
    )
    small = ParagraphStyle(
        "ReportSmall",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#475569"),
    )
    heading = ParagraphStyle(
        "ReportHeading",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#111827"),
        spaceBefore=4,
        spaceAfter=3,
    )

    def footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(LEFT, 9 * mm, institution.get("name") or "Sistema de Gestão de Cursos")
        canvas.drawRightString(
            PAGE_WIDTH - RIGHT,
            9 * mm,
            f"Página {doc.page}",
        )
        canvas.restoreState()

    story: list[Any] = []
    story.append(
        Paragraph(_escape(institution.get("name") or "Sistema de Gestão de Cursos"), institution_style)
    )
    contacts = []
    if institution.get("document"):
        contacts.append(f"CNPJ/CPF: {institution['document']}")
    if institution.get("address"):
        contacts.append(institution["address"])
    if contacts:
        story.append(Paragraph(_escape(" · ".join(contacts)), small))
    contact2 = []
    if institution.get("phone"):
        contact2.append(f"Telefone: {institution['phone']}")
    if institution.get("email"):
        contact2.append(f"E-mail: {institution['email']}")
    if contact2:
        story.append(Paragraph(_escape(" · ".join(contact2)), small))
    story.append(Spacer(1, 4 * mm))
    story.append(HRFlowable(width="100%", color=colors.HexColor("#cbd5e1")))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(_escape(title), title_style))
    story.append(
        Paragraph(
            "Gerado em " + format_datetime_br(result.generated_at),
            small,
        )
    )
    story.append(Paragraph(_escape("Filtros: " + " · ".join(result.filters_summary)), small))
    story.append(Spacer(1, 3 * mm))
    story.append(_summary_flowable(result))
    story.append(Spacer(1, 2 * mm))

    for index, table in enumerate(result.tables):
        if index:
            story.append(PageBreak())
        story.append(Paragraph(_escape(table.title), heading))
        if not table.rows:
            story.append(Paragraph("Nenhum registro encontrado para os filtros informados.", small))
            continue
        body_size = 7.0 if len(table.columns) >= 10 else 7.8
        story.append(_table_flowable(table, body_size=body_size))
        if table.limited:
            story.append(
                Paragraph(
                    f"Prévia limitada a {len(table.rows)} de {table.total_rows} "
                    "registro(s). O PDF inclui todos os registros.",
                    small,
                )
            )

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
