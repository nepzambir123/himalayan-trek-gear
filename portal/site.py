"""The admin portal. Django's admin gives us forms, search, permissions and history; this adds the menu, dashboard and reports."""
from django.contrib.admin.sites import AdminSite
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path
from django.utils.functional import cached_property

# Heading: models in the order they show.
MENU = [
    ('Catalogue', ['shop.product', 'shop.category', 'shop.deliveryarea']),
    ('Trekking', ['treks.destination', 'treks.trekpackage', 'treks.trekkinglocation', 'treks.facility', 'treks.booking', 'treks.guide']),
    ('Sales', ['shop.order', 'shop.payment', 'portal.customer', 'shop.review', 'website.contactmessage']),
    ('Marketing', ['shop.coupon', 'shop.offer', 'website.banner', 'website.subscriber']),
    ('Website', ['website.aboutpage', 'website.teammember', 'website.galleryphoto', 'website.post', 'website.faq', 'website.testimonial']),
    ('Staff', ['portal.staffmember', 'auth.group']),
    ('Settings', ['shop.shopinfo', 'admin.logentry']),
]

NAMES = {'Group': 'Roles', 'LogEntry': 'Activity log'}  # clearer than Django's own names


class PortalSite(AdminSite):
    site_header = site_title = 'Himalayan Trek Gear'
    index_title = 'Dashboard'

    @cached_property
    def login_form(self):
        from .forms import StaffLoginForm
        return StaffLoginForm

    def get_urls(self):
        return [
            path('reports/', self.admin_view(self.report_home), name='reports'),
            path('reports/<slug:kind>/', self.admin_view(self.report), name='report'),
            path('backup/', self.admin_view(self.backup), name='backup'),
        ] + super().get_urls()

    def get_app_list(self, request, app_label=None):
        apps = super().get_app_list(request, app_label)
        if app_label:
            return apps
        for app in apps:
            for m in app['models']:
                m['name'] = NAMES.get(m['object_name'], m['name'])
        found = {f"{app['app_label']}.{m['object_name'].lower()}": m for app in apps for m in app['models']}
        menu = [(title, [found.pop(name) for name in names if name in found]) for title, names in MENU]
        menu.append(('Other', list(found.values())))
        return [{'name': title, 'app_label': title.lower(), 'app_url': models[0]['admin_url'] or '', 'has_module_perms': True, 'models': models}
                for title, models in menu if models]

    def each_context(self, request):
        return {**super().each_context(request), 'report_links': self.allowed_reports(request)}

    def index(self, request, extra_context=None):
        from .dashboard import dashboard
        return super().index(request, {'board': dashboard(request.user), **(extra_context or {})})

    def allowed_reports(self, request):
        from .reports import REPORTS, TITLES
        return {kind: TITLES[kind] for kind, (_, permission) in REPORTS.items() if request.user.has_perm(permission)}

    def report_home(self, request):
        allowed = self.allowed_reports(request)
        if not allowed:
            raise PermissionDenied
        return redirect('admin:report', next(iter(allowed)))

    def report(self, request, kind):
        from . import charts, exports
        from .forms import ReportForm
        from .reports import REPORTS
        if kind not in REPORTS:
            raise Http404
        make, permission = REPORTS[kind]
        if not request.user.has_perm(permission):
            raise PermissionDenied
        form, found = ReportForm(request.GET), None
        if form.is_valid():
            data = form.cleaned_data
            found = make(data['start'], data['end'], data['each'])
            dates = f"{data['start']:%d %b %Y} to {data['end']:%d %b %Y}"
            filename = f"{kind}-{data['start']}-to-{data['end']}"
            if request.GET.get('file') == 'excel':
                return exports.attachment(exports.excel(found, dates), exports.EXCEL, f'{filename}.xlsx')
            if request.GET.get('file') == 'pdf':
                return exports.attachment(exports.pdf(found, dates), 'application/pdf', f'{filename}.pdf')
        return TemplateResponse(request, 'portal/report.html', {
            **self.each_context(request), 'title': found.title if found else 'Reports', 'kind': kind, 'form': form, 'report': found,
            'has_periods': kind in ('sales', 'bookings', 'revenue'),
            'chart': charts.columns(found.chart, found.chart_money) if found and found.chart else None,
            'bars': charts.bars([(row[0], row[1 if kind == 'treks' else -1]) for row in found.rows[:10]]) if found and not found.chart else None})

    def backup(self, request):
        """Everything is in this file, customer details included, so only the owner may take it."""
        if not request.user.is_superuser:
            raise PermissionDenied
        if request.method == 'POST':
            from django.contrib.admin.models import CHANGE, LogEntry
            from django.contrib.contenttypes.models import ContentType

            from .backup import make
            from .exports import attachment
            name, data = make()
            LogEntry.objects.create(user=request.user, content_type=ContentType.objects.get_for_model(request.user), object_id=request.user.pk,
                                    object_repr=name, action_flag=CHANGE, change_message='Downloaded a database backup.')
            return attachment(data, 'application/octet-stream', name)
        return TemplateResponse(request, 'portal/backup.html', {**self.each_context(request), 'title': 'Database backup'})
