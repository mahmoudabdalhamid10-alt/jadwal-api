"""The Excel file the customer downloads. Two sheets a person can work in."""

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

from .models import Invoice

NAVY = "1F3864"
LIGHT = "DCE6F1"
MONEY = "#,##0.00"

THIN = Side(style="thin", color="B4C6E7")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _title(sheet, text: str, span: int) -> None:
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=span)
    cell = sheet.cell(row=1, column=1, value=text)
    cell.font = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor=NAVY)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.row_dimensions[1].height = 30


def _label(sheet, row: int, label: str, value, money: bool = False, strong: bool = False) -> None:
    left = sheet.cell(row=row, column=1, value=label)
    left.font = Font(bold=strong, size=12 if strong else 11)
    left.alignment = Alignment(horizontal="right", vertical="center")
    left.fill = PatternFill("solid", fgColor=LIGHT)
    left.border = BOX
    right = sheet.cell(row=row, column=2, value=value)
    right.alignment = Alignment(horizontal="right", vertical="center")
    right.border = BOX
    right.font = Font(bold=strong, size=12 if strong else 11)
    if money:
        right.number_format = MONEY


def _print_ready(sheet) -> None:
    """One page wide when someone prints it, which is how these sheets get filed."""
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.page_setup.orientation = "portrait"


def build(invoice: Invoice) -> bytes:
    book = Workbook()

    head = book.active
    head.title = "الفاتورة"
    head.sheet_view.rightToLeft = True
    _title(head, "جدول — فاتورة", 2)

    rows = [
        ("المورد", invoice.vendor, False),
        ("رقم الفاتورة", invoice.invoice_number, False),
        ("التاريخ", invoice.date, False),
        ("العملة", invoice.currency, False),
    ]
    row = 3
    for label, value, _ in rows:
        _label(head, row, label, value if value is not None else "")
        row += 1

    row += 1
    _label(head, row, "المجموع الفرعي", invoice.subtotal, money=True)
    row += 1
    _label(head, row, "الضريبة", invoice.tax, money=True)
    row += 1
    _label(head, row, "الإجمالي", invoice.total, money=True, strong=True)

    if invoice.warnings:
        row += 2
        cell = head.cell(row=row, column=1, value="ملاحظات للمراجعة")
        cell.font = Font(bold=True, color="C00000")
        for note in invoice.warnings:
            row += 1
            note_cell = head.cell(row=row, column=1, value=note)
            note_cell.alignment = Alignment(horizontal="right")
            head.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)

    head.column_dimensions["A"].width = 22
    head.column_dimensions["B"].width = 38
    _print_ready(head)

    items = book.create_sheet("البنود")
    items.sheet_view.rightToLeft = True
    headers = ["م", "البيان", "الكمية", "سعر الوحدة", "الإجمالي"]
    for index, header in enumerate(headers, start=1):
        cell = items.cell(row=1, column=index, value=header)
        cell.font = Font(bold=True, color="FFFFFF", size=12)
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = BOX
    items.row_dimensions[1].height = 26

    row = 2
    for index, item in enumerate(invoice.line_items, start=1):
        items.cell(row=row, column=1, value=index).alignment = Alignment(horizontal="center")
        items.cell(row=row, column=2, value=item.description).alignment = Alignment(horizontal="right")
        for column, value in ((3, item.quantity), (4, item.unit_price), (5, item.amount)):
            cell = items.cell(row=row, column=column, value=value)
            cell.alignment = Alignment(horizontal="left")
            if value is not None:
                cell.number_format = MONEY
        for column in range(1, 6):
            items.cell(row=row, column=column).border = BOX
        row += 1

    if invoice.line_items:
        items.cell(row=row, column=2, value="مجموع البنود").font = Font(bold=True)
        total_cell = items.cell(row=row, column=5, value=f"=SUM(E2:E{row - 1})")
        total_cell.font = Font(bold=True)
        total_cell.number_format = MONEY
        for column in range(1, 6):
            items.cell(row=row, column=column).fill = PatternFill("solid", fgColor=LIGHT)
            items.cell(row=row, column=column).border = BOX
    else:
        items.cell(row=2, column=2, value="مفيش بنود مقروءة في الصورة، اكتبها هنا").alignment = Alignment(horizontal="right")

    for column, width in ((1, 6), (2, 46), (3, 12), (4, 16), (5, 16)):
        items.column_dimensions[get_column_letter(column)].width = width
    items.freeze_panes = "A2"
    _print_ready(items)

    if invoice.ocr_text:
        raw = book.create_sheet("النص المقروء")
        raw.sheet_view.rightToLeft = True
        raw.cell(row=1, column=1, value="النص اللي اتقرأ من الصورة").font = Font(bold=True, size=12)
        for index, line in enumerate(invoice.ocr_text.splitlines(), start=2):
            raw.cell(row=index, column=1, value=line).alignment = Alignment(horizontal="right")
        raw.column_dimensions["A"].width = 90

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
