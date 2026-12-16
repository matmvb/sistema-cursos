"""Geração de planilhas Excel (.xlsx) dos relatórios com openpyxl."""

from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.services.report_service import ReportColumn, ReportResult, ReportTable

MONEY_FORMAT = '"R$" #,##0.00'
DATE_FORMAT = "DD/MM/YYYY"
DATETIME_FORMAT = "DD/MM/YYYY HH:MM"
PERCENT_FORMAT = '0.0"%"'

HEADER_FILL = PatternFill("solid", fgColor="1E3A8A")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
TOTAL_FILL = PatternFill("solid", fgColor="E2E8F0")
TOTAL_FONT = Font(bold=True, size=10)
THIN = Side(style="thin", color="CBD5E1")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _sheet_title(title: str, used: set[str]) -> str:
    cleaned = "".join(char for char in title if char not in '[]:*?/\\').strip() or "Dados"
    cleaned = cleaned[:31]
    candidate = cleaned
    index = 2
    while candidate in used:
        suffix = f" ({index})"
        candidate = cleaned[: 31 - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def _safe_text(value: Any) -> str:
    text = "" if value is None else str(value)
    return text


def _write_cell(cell, value: Any, column: ReportColumn) -> None:
    if value is None or value == "":
        cell.value = None
        return
    if column.kind == "money":
        cell.value = round(int(value) / 100, 2)
        cell.number_format = MONEY_FORMAT
        cell.alignment = Alignment(horizontal="right")
    elif column.kind == "date":
        cell.value = value if isinstance(value, date) else value
        cell.number_format = DATE_FORMAT
        cell.alignment = Alignment(horizontal="center")
    elif column.kind == "datetime":
        cell.value = value if isinstance(value, datetime) else value
        cell.number_format = DATETIME_FORMAT
        cell.alignment = Alignment(horizontal="center")
    elif column.kind == "percent":
        cell.value = float(Decimal(value))
        cell.number_format = PERCENT_FORMAT
        cell.alignment = Alignment(horizontal="right")
    elif column.kind == "int":
        cell.value = int(value)
        cell.alignment = Alignment(horizontal="right")
    else:
        text = _safe_text(value)
        cell.value = text
        if text.startswith(("=", "+", "-", "@")):
            cell.quotePrefix = True


def _column_widths(table: ReportTable) -> list[int]:
    widths: list[int] = []
    for column in table.columns:
        width = len(column.label) + 2
        for row in table.rows:
            value = row.get(column.key)
            if isinstance(value, datetime):
                rendered = "00/00/0000 00:00"
            elif isinstance(value, date):
                rendered = "00/00/0000"
            elif column.kind == "money":
                rendered = "R$ 000.000,00"
            elif column.kind == "percent":
                rendered = "000,0%"
            else:
                rendered = "" if value is None else str(value)
            width = max(width, min(len(rendered) + 2, 60))
        widths.append(max(8, min(width, 60)))
    return widths


def _write_table_sheet(workbook: Workbook, table: ReportTable, used: set[str]) -> str:
    sheet = workbook.create_sheet(_sheet_title(table.title, used))
    headers = [column.label for column in table.columns]
    sheet.append(headers)
    for index, column in enumerate(table.columns, start=1):
        cell = sheet.cell(row=1, column=index)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    sheet.row_dimensions[1].height = 28

    for row_index, row in enumerate(table.rows, start=2):
        for column_index, column in enumerate(table.columns, start=1):
            cell = sheet.cell(row=row_index, column=column_index)
            _write_cell(cell, row.get(column.key), column)
            cell.border = BORDER

    data_end = 1 + len(table.rows)
    totals = table.totals
    if totals:
        total_row = data_end + 1
        for index, column in enumerate(table.columns, start=1):
            cell = sheet.cell(row=total_row, column=index)
            if index == 1:
                cell.value = totals.get("_label", "Total")
            elif column.key in totals and totals[column.key] is not None:
                _write_cell(cell, totals[column.key], column)
            cell.font = TOTAL_FONT
            cell.fill = TOTAL_FILL
            cell.border = BORDER
        data_end = total_row

    sheet.freeze_panes = "A2"
    if table.rows:
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(table.columns))}{1 + len(table.rows)}"
    widths = _column_widths(table)
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.sheet_view.showGridLines = False
    return sheet.title


def build_report_excel(result: ReportResult) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    used: set[str] = set()
    for table in result.tables:
        _write_table_sheet(workbook, table, used)

    summary = workbook.create_sheet(_sheet_title("Resumo", used))
    summary.sheet_view.showGridLines = False
    summary["A1"] = "Relatório"
    summary["B1"] = result.definition.title
    summary["A2"] = "Gerado em"
    summary["B2"] = result.generated_at.strftime("%d/%m/%Y %H:%M")
    summary["A3"] = "Filtros"
    summary["B3"] = " · ".join(result.filters_summary)
    summary["A5"] = "Indicador"
    summary["B5"] = "Valor"
    for cell in (summary["A5"], summary["B5"]):
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = BORDER
    for index, item in enumerate(result.summary, start=6):
        summary.cell(row=index, column=1, value=item["label"]).border = BORDER
        value_cell = summary.cell(row=index, column=2, value=item["value"])
        value_cell.border = BORDER
        value_cell.alignment = Alignment(horizontal="right")
    summary["A1"].font = Font(bold=True)
    summary["A2"].font = Font(bold=True)
    summary["A3"].font = Font(bold=True)
    summary.column_dimensions["A"].width = 28
    summary.column_dimensions["B"].width = 60

    workbook.properties.title = f"Relatório de {result.definition.title}"
    workbook.properties.creator = "Sistema de Gestão de Cursos"
    workbook.properties.description = " · ".join(result.filters_summary)

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
