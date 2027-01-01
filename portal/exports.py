"""Turn a report into an Excel or PDF file."""
from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY, GREEN, PALE = '0B1F33', '1B5E3F', 'EAF2EE'
EXCEL = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def attachment(data, kind, filename):
    return HttpResponse(data, content_type=kind, headers={'Content-Disposition': f'attachment; filename="{filename}"'})


def sheet(title, columns, rows, money=(), heading=(), totals=None):
    book = Workbook()
    page = book.active
    page.title = title[:31]
    for line in heading:
        page.append([line])
        page.cell(page.max_row, 1).font = Font(bold=page.max_row == 1, size=14 if page.max_row == 1 else 11)
    page.append(list(columns))
    top = page.max_row
    for cell in page[top]:
        cell.font, cell.fill = Font(bold=True, color='FFFFFF'), PatternFill('solid', fgColor=NAVY)
    page.freeze_panes = f'A{top + 1}'
    for row in [*rows, *([totals] if totals else [])]:
        page.append(list(row))
        for n, cell in enumerate(page[page.max_row]):
            if isinstance(cell.value, str):
                cell.data_type = 's'  # text that starts with = must never run as a formula
            else:
                cell.number_format, cell.alignment = '#,##0', Alignment(horizontal='right')
    if totals:
        for cell in page[page.max_row]:
            cell.font = Font(bold=True)
    for n, title in enumerate(columns, 1):
        longest = max([len(str(title))] + [len(str(row[n - 1])) for row in rows])
        page.column_dimensions[get_column_letter(n)].width = min(longest + 4, 50)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def excel(report, dates):
    columns = [f'{c} (NPR)' if n in report.money else c for n, c in enumerate(report.columns)]
    return sheet(report.title, columns, report.rows, heading=[f'Himalayan Trek Gear: {report.title}', dates, report.note, ''], totals=report.totals)


def pdf(report, dates):
    out, styles = BytesIO(), getSampleStyleSheet()
    page = SimpleDocTemplate(out, pagesize=landscape(A4) if len(report.columns) > 5 else A4, title=report.title,
                             author='Himalayan Trek Gear', leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40)

    def text(value, n):
        return f'{value:,}' if isinstance(value, int) else Paragraph(escape(str(value)), styles['BodyText'])

    rows = [[text(value, n) for n, value in enumerate(row)] for row in [*report.rows, report.totals]]
    heads = [f'{c} (NPR)' if n in report.money else c for n, c in enumerate(report.columns)]
    first = page.width * (.4 if len(heads) < 5 else .28)
    table = Table([heads, *rows], repeatRows=1, colWidths=[first] + [(page.width - first) / (len(heads) - 1)] * (len(heads) - 1))
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(f'#{NAVY}')), ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'), ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (1, 0), (-1, -1), 'RIGHT'), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LINEBELOW', (0, 1), (-1, -1), .5, colors.HexColor('#D5DDD9')), ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor(f'#{PALE}'))]))
    page.build([Paragraph('Himalayan Trek Gear', styles['Normal']), Paragraph(report.title, styles['Title']), Paragraph(escape(dates), styles['Normal']),
                Paragraph(report.note, styles['Normal']), Spacer(1, 14), table])
    return out.getvalue()
