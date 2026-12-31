from django.contrib import admin

from .models import Booking, ItineraryDay, TrekPackage


class DayInline(admin.TabularInline):
    model = ItineraryDay
    extra = 1


@admin.register(TrekPackage)
class TrekPackageAdmin(admin.ModelAdmin):
    inlines = [DayInline]
    list_display = ['name', 'price_npr', 'duration_days', 'difficulty', 'is_sample', 'active']
    list_editable = ['price_npr', 'duration_days', 'difficulty', 'is_sample', 'active']


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ['id', 'package_name', 'name', 'phone', 'people', 'date', 'total_npr', 'status']
    list_filter = ['status', 'package']
    search_fields = ['name', 'email', 'phone']
    readonly_fields = ['user', 'package', 'package_name', 'people', 'price_npr', 'total_npr', 'created_at']
    actions = ['confirm', 'cancel']

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description='Confirm selected bookings', permissions=['change'])
    def confirm(self, request, queryset):
        self.message_user(request, f'{queryset.update(status=Booking.Status.CONFIRMED)} confirmed.')

    @admin.action(description='Cancel selected bookings', permissions=['change'])
    def cancel(self, request, queryset):
        self.message_user(request, f'{queryset.update(status=Booking.Status.CANCELLED)} cancelled.')
