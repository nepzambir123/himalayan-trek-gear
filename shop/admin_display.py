"""Small pieces shared by the admin pages of every app."""
from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import capfirst


def badge(value, label):
    """A coloured label for admin lists. Colours are in static/css/admin.css."""
    return format_html('<span class="badge badge-{}">{}</span>', value, label)


def thumbnail(image):
    # The name is in the next column, so the photo needs no description.
    return format_html('<img class="thumb" src="{}" alt="" loading="lazy">', image.url) if image else ''


class PlainTitle:
    """Lists are called "Bookings", not "Select booking to change"."""
    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {'title': capfirst(self.opts.verbose_name_plural), **(extra_context or {})})


class PortalAdmin(PlainTitle, admin.ModelAdmin):
    list_per_page = 25


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False
    show_change_link = True

    def get_readonly_fields(self, request, obj=None):
        return self.fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class SingleAdmin(PortalAdmin):
    """For something there is only one of. The menu opens it straight away."""
    def changelist_view(self, request, extra_context=None):
        found = self.model.objects.first()
        page = 'change' if found else 'add'
        if not found and not self.has_add_permission(request):
            return super().changelist_view(request, extra_context)
        url = reverse(f'admin:{self.opts.app_label}_{self.opts.model_name}_{page}', args=[found.pk] if found else [])
        return HttpResponseRedirect(url)

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not self.model.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
