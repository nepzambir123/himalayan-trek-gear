"""The invoice, to print or to download as a PDF. Staff and the customer see the same one."""
from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.template.response import TemplateResponse

from .models import Order, Payment, ShopInfo
from .templatetags.money import npr, rupees


def lines(thing):
    """What is charged, as (item, quantity, price of one, amount)."""
    if isinstance(thing, Order):
        rows = [(', '.join(filter(None, [i.product_name, i.size, i.colour])), i.quantity, i.unit_price_npr, i.line_total) for i in thing.items.all()]
        if thing.discount_npr:
            rows.append((f'Coupon {thing.coupon or ""}'.strip(), '', '', -thing.discount_npr))
        return rows + [(f'Delivery, {thing.delivery_area}', '', '', thing.delivery_fee_npr)]
    what = f'{thing.package_name}, {thing.date:%d %b %Y} to {thing.last_day:%d %b %Y}'
    if thing.is_group:
        return [(f'{what}, group package for {thing.people} people', 1, thing.price_npr, thing.total_npr)]
    return [(what, thing.people, thing.price_npr, thing.total_npr)]


def number(thing):
    return f"{'OR' if isinstance(thing, Order) else 'TB'}-{thing.pk:05}"


def context(thing):
    return {'x': thing, 'number': number(thing), 'lines': lines(thing), 'shop': ShopInfo.objects.first(),
            'payments': thing.payments.filter(status=Payment.Status.VERIFIED).order_by('verified_at')}


def reply(request, thing):
    """The page to print, or the PDF when the address ends in ?file=pdf."""
    data = context(thing)
    if request.GET.get('file') == 'pdf':
        file = pdf(data)
        if file:
            return HttpResponse(file, content_type='application/pdf', headers={
                'Content-Disposition': f'attachment; filename="invoice-{data["number"]}.pdf"', 'Cache-Control': 'private, no-store'})
    return TemplateResponse(request, 'portal/invoice.html', data)


def pdf(data):
    """None if the invoice has letters the PDF font lacks, like Nepali. The page to print shows those correctly."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    x, shop, used = data['x'], data['shop'], []

    def text(*parts, style='BodyText'):
        words = [str(p) for p in parts if p]
        used.extend(words)
        return Paragraph('<br/>'.join(escape(w) for w in words), styles[style])

    styles = getSampleStyleSheet()
    rows = [['Item', 'Quantity', 'Price', 'Amount']]
    rows += [[text(what), n, npr(each) if each else '', rupees(amount)] for what, n, each, amount in data['lines']]
    items = len(rows)
    rows.append([text('Total'), '', '', npr(x.total_npr)])
    for p in data['payments']:
        label = f'{p.get_kind_display()}, {p.get_method_display()}, {p.verified_at:%d %b %Y}' + (f' ({p.reference})' if p.reference else '')
        rows.append([text(label), '', '', rupees(-p.signed_npr)])
    if x.status != 'cancelled':
        rows.append([text('Still to pay'), '', '', rupees(x.remaining_npr)])

    out = BytesIO()
    page = SimpleDocTemplate(out, pagesize=A4, title=f'Invoice {data["number"]}', author='Himalayan Trek Gear',
                             leftMargin=48, rightMargin=48, topMargin=48, bottomMargin=48)
    table = Table(rows, repeatRows=1, colWidths=[page.width * part for part in (.52, .12, .18, .18)])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#123C2B')), ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('ALIGN', (1, 0), (-1, -1), 'RIGHT'), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('FONTNAME', (0, items), (-1, items), 'Helvetica-Bold'), ('LINEBELOW', (0, 1), (-1, -1), .5, colors.HexColor('#CBD5CF'))]))
    seller = [shop.address, shop.phone, shop.email, shop.pan_number and f'PAN/VAT: {shop.pan_number}'] if shop else []
    parts = [text('Himalayan Trek Gear', style='Heading2'), text(*seller), Spacer(1, 12), text(f'Invoice {data["number"]}', style='Title'),
             text(f'{x.created_at:%d %B %Y}', 'CANCELLED' if x.status == 'cancelled' else ''), Spacer(1, 8),
             text('For', x.name, x.phone, getattr(x, 'email', ''), getattr(x, 'address', '')), Spacer(1, 14), table, Spacer(1, 14)]
    if shop and shop.invoice_note:
        parts.append(text(shop.invoice_note))
    try:
        ''.join(used).encode('cp1252')
    except UnicodeEncodeError:
        return None
    page.build(parts)
    return out.getvalue()
