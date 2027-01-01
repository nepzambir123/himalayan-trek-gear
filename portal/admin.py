from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin.models import LogEntry
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.db.models import Count

from shop.admin_display import PlainTitle, PortalAdmin, ReadOnlyInline, badge
from shop.models import Order
from treks.models import Booking

from .models import Customer, StaffMember

admin.site.unregister(User)  # split into Customers and Staff members below


class OrderHistory(ReadOnlyInline):
    model = Order
    verbose_name_plural = 'Order history'
    fields = ['created_at', 'total_npr', 'payment_status', 'status']
    readonly_fields = fields


class BookingHistory(ReadOnlyInline):
    model = Booking
    verbose_name_plural = 'Trek booking history'
    fields = ['package_name', 'date', 'people', 'total_npr', 'status']


@admin.register(Customer)
class CustomerAdmin(PortalAdmin):
    inlines = [OrderHistory, BookingHistory]
    list_display = ['person', 'email', 'phone', 'number_of_orders', 'number_of_bookings', 'state', 'date_joined']
    list_filter = ['is_active']
    search_fields = ['first_name', 'last_name', 'email', 'username', 'orders__phone', 'bookings__phone']
    date_hierarchy = 'date_joined'
    fieldsets = [
        (None, {'fields': ['first_name', 'last_name', 'email', 'phone', 'last_address']}),
        ('For treks', {'fields': ['birth_date', 'emergency_contact']}),
        ('Account', {'fields': ['is_active', 'username', 'date_joined', 'last_login']}),
    ]
    actions = ['block', 'unblock']

    def get_queryset(self, request):
        return (super().get_queryset(request).select_related('details').prefetch_related('orders', 'bookings')
                .annotate(order_count=Count('orders', distinct=True), booking_count=Count('bookings', distinct=True)))

    def get_readonly_fields(self, request, obj=None):
        # With Supabase login the email belongs to Supabase, so changing it only here would break it.
        return ['username', 'phone', 'last_address', 'birth_date', 'emergency_contact', 'date_joined', 'last_login'] + (['email'] if settings.SUPABASE_AUTH else [])

    def has_add_permission(self, request):
        return False  # customers sign up themselves

    @admin.display(description='Name', ordering='first_name')
    def person(self, customer):
        return str(customer)

    @admin.display(description='Phone')
    def phone(self, customer):
        latest = next(iter(customer.orders.all()), None) or next(iter(customer.bookings.all()), None)
        saved = getattr(customer, 'details', None)
        return (saved.phone if saved else '') or (latest.phone if latest else '-')

    @admin.display(description='Date of birth')
    def birth_date(self, customer):
        saved = getattr(customer, 'details', None)
        return (saved and saved.birth_date) or '-'

    @admin.display(description='Emergency contact')
    def emergency_contact(self, customer):
        saved = getattr(customer, 'details', None)
        return (saved and ', '.join(filter(None, [saved.emergency_name, saved.emergency_phone]))) or '-'

    @admin.display(description='Last delivery address')
    def last_address(self, customer):
        latest = next(iter(customer.orders.all()), None)
        return f'{latest.address}, {latest.delivery_area}' if latest else '-'

    @admin.display(description='Orders', ordering='order_count')
    def number_of_orders(self, customer):
        return customer.order_count

    @admin.display(description='Bookings', ordering='booking_count')
    def number_of_bookings(self, customer):
        return customer.booking_count

    @admin.display(description='Account', ordering='is_active')
    def state(self, customer):
        return badge('paid', 'Active') if customer.is_active else badge('cancelled', 'Blocked')

    def switch(self, request, queryset, active, word):
        done = 0
        for customer in queryset.exclude(is_active=active):
            Customer.objects.filter(pk=customer.pk).update(is_active=active)
            self.log_change(request, customer, f'{word}.')
            done += 1
        self.message_user(request, f'{done} {word.lower()}.', messages.SUCCESS if done else messages.WARNING)

    @admin.action(description='Block selected customers from logging in', permissions=['change'])
    def block(self, request, queryset):
        self.switch(request, queryset, False, 'Blocked')

    @admin.action(description='Unblock selected customers', permissions=['change'])
    def unblock(self, request, queryset):
        self.switch(request, queryset, True, 'Unblocked')


@admin.register(StaffMember)
class StaffMemberAdmin(PlainTitle, UserAdmin):
    """Only an owner (superuser) manages staff, because anyone who can edit staff could give themselves every permission."""
    list_display = ['username', 'email', 'first_name', 'last_name', 'roles', 'is_superuser', 'is_active', 'last_login']
    list_filter = ['is_active', 'is_superuser', 'groups']
    list_per_page = 25
    fieldsets = [
        (None, {'fields': ['username', 'password']}),
        ('Personal details', {'fields': ['first_name', 'last_name', 'email']}),
        ('What they may do', {'fields': ['is_active', 'groups', 'user_permissions', 'is_superuser'],
                              'description': 'Choose one or more roles. The owner tick gives every permission.'}),
        ('Dates', {'fields': ['last_login', 'date_joined']}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('groups')

    def get_readonly_fields(self, request, obj=None):
        fixed = ['last_login', 'date_joined']
        return fixed + ['is_active', 'is_superuser'] if obj and obj.pk == request.user.pk else fixed  # you cannot lock yourself out

    def owner(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_module_permission(self, request):
        return self.owner(request)

    def has_view_permission(self, request, obj=None):
        return self.owner(request)

    def has_add_permission(self, request):
        return self.owner(request)

    def has_change_permission(self, request, obj=None):
        return self.owner(request)

    def has_delete_permission(self, request, obj=None):
        return self.owner(request) and not (obj and obj.pk == request.user.pk)

    def save_model(self, request, obj, form, change):
        obj.is_staff = True
        super().save_model(request, obj, form, change)

    @admin.display(description='Roles')
    def roles(self, member):
        return ', '.join(g.name for g in member.groups.all()) or '-'


@admin.register(LogEntry)
class ActivityAdmin(PortalAdmin):
    list_display = ['action_time', 'user', 'what', 'content_type', 'object_repr', 'details']
    list_display_links = None
    list_filter = ['action_flag', ('user', admin.RelatedOnlyFieldListFilter), ('content_type', admin.RelatedOnlyFieldListFilter)]
    search_fields = ['object_repr', 'change_message', 'user__username']
    list_select_related = ['user', 'content_type']
    date_hierarchy = 'action_time'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description='Action', ordering='action_flag')
    def what(self, entry):
        return badge(*{1: ('paid', 'Added'), 2: ('confirmed', 'Changed'), 3: ('cancelled', 'Deleted')}[entry.action_flag])

    @admin.display(description='Details')
    def details(self, entry):
        return entry.get_change_message()
