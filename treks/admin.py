from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Count
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from shop.admin import InvoiceMixin, PaymentInline
from shop.admin_display import PortalAdmin, ReadOnlyInline, badge, thumbnail
from shop.templatetags.money import npr

from .emails import tell_customer
from .models import Booking, Closure, Destination, Facility, Guide, GuideLeave, ItineraryDay, TrekImage, TrekPackage, total_for


class DayInline(admin.TabularInline):
    model = ItineraryDay
    extra = 1


class TrekImageInline(admin.TabularInline):
    model = TrekImage
    extra = 1


class ClosureInline(admin.TabularInline):
    model = Closure
    extra = 1


@admin.register(Destination)
class DestinationAdmin(PortalAdmin):
    list_display = ['photo', 'name', 'number_of_packages', 'best_season', 'order', 'active']
    list_display_links = ['name']
    list_editable = ['order', 'active']
    list_filter = ['active']
    search_fields = ['name', 'summary']
    prepopulated_fields = {'slug': ['name']}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(size=Count('packages'))

    @admin.display(description='Photo')
    def photo(self, destination):
        return thumbnail(destination.image)

    @admin.display(description='Packages', ordering='size')
    def number_of_packages(self, destination):
        return destination.size


@admin.register(Facility)
class FacilityAdmin(PortalAdmin):
    list_display = ['name', 'description', 'icon', 'order']
    list_editable = ['order']
    search_fields = ['name']


@admin.register(TrekPackage)
class TrekPackageAdmin(PortalAdmin):
    inlines = [DayInline, ClosureInline, TrekImageInline]
    list_display = ['photo', 'name', 'price_npr', 'group_price_npr', 'duration_days', 'difficulty', 'featured', 'bookable', 'active']
    list_display_links = ['name']
    list_editable = ['price_npr', 'group_price_npr', 'duration_days', 'difficulty', 'featured', 'bookable', 'active']
    list_filter = ['destination', 'difficulty', 'active', 'bookable', 'is_sample']
    search_fields = ['name', 'location', 'summary']
    actions = ['switch_on', 'switch_off']
    fieldsets = [
        (None, {'fields': ['name', 'destination', 'location', 'summary', 'description', 'duration_days', 'difficulty', 'highest_point_m', 'best_season',
                           'featured', 'is_sample']}),
        ('Per-person price', {'fields': ['price_npr', 'max_people']}),
        ('Group price', {'fields': ['group_price_npr', 'group_size', 'group_min', 'group_max']}),
        ('Availability', {'fields': ['active', 'bookable', 'places_per_date'], 'description': 'Add closed dates further down this page.'}),
        ('Facilities', {'fields': ['facilities']}),
        ('Main photo', {'fields': ['image', 'image_description', 'image_credit', 'image_source']}),
        ('Weather forecast', {'fields': ['weather_place', 'latitude', 'longitude']}),
        ('More details', {'fields': ['accommodation', 'meals', 'transportation', 'guide_services', 'included', 'excluded', 'safety']}),
    ]

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == 'facilities':
            kwargs['widget'] = forms.CheckboxSelectMultiple
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def get_changeform_initial_data(self, request):
        # New packages start with everything included.
        return {'facilities': list(Facility.objects.values_list('pk', flat=True)), **super().get_changeform_initial_data(request)}

    @admin.display(description='Photo')
    def photo(self, trek):
        return thumbnail(trek.image)

    @admin.action(description='Activate selected packages', permissions=['change'])
    def switch_on(self, request, queryset):
        self.message_user(request, f'{queryset.update(active=True)} activated.', messages.SUCCESS)

    @admin.action(description='Deactivate selected packages', permissions=['change'])
    def switch_off(self, request, queryset):
        self.message_user(request, f'{queryset.update(active=False)} deactivated.', messages.SUCCESS)


class LeaveInline(admin.TabularInline):
    model = GuideLeave
    extra = 1


class TripInline(ReadOnlyInline):
    model = Booking
    verbose_name_plural = 'Trips'
    fields = ['package_name', 'date', 'people', 'status']


@admin.register(Guide)
class GuideAdmin(PortalAdmin):
    inlines = [LeaveInline, TripInline]
    list_display = ['name', 'phone', 'languages', 'licence_number', 'today', 'on_website', 'active']
    list_filter = ['active', 'on_website']
    search_fields = ['name', 'phone', 'languages', 'licence_number']

    @admin.display(description='Today')
    def today(self, guide):
        day = timezone.localdate()
        if not guide.active:
            return badge('none', 'Not working')
        if guide.leave.filter(starts__lte=day, ends__gte=day).exists():
            return badge('new', 'Away')
        trips = guide.bookings.filter(status=Booking.Status.CONFIRMED, date__lte=day).select_related('package')
        return badge('confirmed', 'On a trek') if any(t.last_day >= day for t in trips) else badge('paid', 'Available')


class BookingAdminForm(forms.ModelForm):
    def clean(self):
        data, booking = super().clean(), self.instance
        date, people, guide = data.get('date'), data.get('people'), data.get('guide')
        status = data.get('status', booking.status)
        if date and 'date' in self.changed_data and date < timezone.localdate():
            self.add_error('date', 'Choose today or a later date.')
        if people and data.get('advance_npr') is not None and data['advance_npr'] > total_for(booking.pricing, booking.price_npr, people):
            self.add_error('advance_npr', 'The advance cannot be more than the total.')
        if date and people and status != Booking.Status.CANCELLED and {'date', 'people', 'status'} & set(self.changed_data):
            TrekPackage.objects.select_for_update().get(pk=booking.package_id)  # customers may be booking the same places
            for field, why in booking.package.problems(booking.pricing, people, date, booking).items():
                # An old booking may break today's rules. Only refuse what this change makes.
                if field in self.changed_data or booking.status == Booking.Status.CANCELLED or (field == 'date' and 'people' in self.changed_data):
                    self.add_error(field, why)
        # Look again whenever something that matters has changed, so an old booking can still get a note.
        if guide and date and status != Booking.Status.CANCELLED and {'guide', 'date', 'status'} & set(self.changed_data):
            Guide.objects.select_for_update().get(pk=guide.pk)  # two people cannot give one guide two trips at once
            booking.date = date
            why = guide.clash(date, booking.last_day, booking)
            if why:
                self.add_error('guide', why)
        return data


@admin.register(Booking)
class BookingAdmin(InvoiceMixin, PortalAdmin):
    form = BookingAdminForm
    inlines = [PaymentInline]
    list_display = ['id', 'package_name', 'name', 'progress', 'date', 'people', 'guide', 'total', 'paid', 'remaining', 'money', 'phone']
    list_display_links = ['id', 'package_name']
    list_filter = ['status', 'package', 'pricing', ('guide', admin.RelatedOnlyFieldListFilter)]
    list_select_related = ['guide']
    search_fields = ['=id', 'name', 'email', 'phone', 'package_name']
    date_hierarchy = 'date'
    autocomplete_fields = ['guide']
    readonly_fields = ['customer', 'package', 'pricing', 'special_requests', 'price', 'total', 'paid', 'remaining', 'money', 'created_at']
    actions = ['confirm', 'complete', 'cancel']
    fieldsets = [
        (None, {'fields': ['status', 'package', 'date', 'people', 'guide', 'created_at']}),
        ('Trekker', {'fields': ['name', 'email', 'phone', 'special_requests', 'customer']}),
        ('Money', {'fields': ['pricing', 'price', 'total', 'advance_npr', 'paid', 'remaining', 'money']}),
        ('Staff only', {'fields': ['staff_note']}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user', 'package').prefetch_related('payments')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.total_npr = total_for(obj.pricing, obj.price_npr, obj.people)
        super().save_model(request, obj, form, change)
        if 'status' in form.changed_data and obj.status in (Booking.Status.CONFIRMED, Booking.Status.CANCELLED):
            self.tell(request, obj, obj.status)
        elif {'date', 'people'} & set(form.changed_data) and obj.status in (Booking.Status.NEW, Booking.Status.CONFIRMED):
            self.tell(request, obj, 'changed')
        if obj.payment_state[1] == 'Refund due':
            messages.warning(request, f'More money was received than is now due. {npr(self.refund_due(obj))} should go back to the customer.')

    def tell(self, request, booking, what):
        def send():
            if tell_customer(request, booking, what):
                messages.info(request, f'{booking}: we emailed {booking.email}.')
            else:
                messages.warning(request, f'{booking}: no email was sent. Please contact {booking.name} on {booking.phone}.')
        transaction.on_commit(send)  # only once the change is really saved

    def refund_due(self, booking):
        return booking.paid_npr if booking.status == Booking.Status.CANCELLED else -booking.remaining_npr

    @admin.display(description='Price')
    def price(self, booking):
        return f"{npr(booking.price_npr)} {'for the group' if booking.is_group else 'per person'}"

    @admin.display(description='Total', ordering='total_npr')
    def total(self, booking):
        return npr(booking.total_npr)

    @admin.display(description='Received')
    def paid(self, booking):
        return npr(booking.paid_npr)

    @admin.display(description='Still to pay')
    def remaining(self, booking):
        return npr(0 if booking.status == Booking.Status.CANCELLED else max(booking.remaining_npr, 0))

    @admin.display(description='Payment')
    def money(self, booking):
        return badge(*booking.payment_state)

    @admin.display(description='Status', ordering='status')
    def progress(self, booking):
        return badge(booking.status, booking.get_status_display())

    @admin.display(description='Customer account')
    def customer(self, booking):
        if not booking.user:
            return 'Booked without an account'
        if booking.user.is_staff:
            return str(booking.user)
        return format_html('<a href="{}">{}</a>', reverse('admin:portal_customer_change', args=[booking.user_id]), booking.user.email or booking.user)

    def change_status(self, request, queryset, old, new, word):
        done = 0
        for booking in queryset.filter(status__in=old):
            if not Booking.objects.filter(pk=booking.pk, status__in=old).update(status=new):
                continue  # someone else changed it first
            booking.status = new
            self.log_change(request, booking, f'{word}.')
            done += 1
            if new != Booking.Status.COMPLETED:
                self.tell(request, booking, new)
            if new == Booking.Status.CANCELLED and booking.paid_npr > 0:
                messages.warning(request, f'{booking}: {npr(booking.paid_npr)} was received. Send it back, then record the refund.')
        self.message_user(request, f'{done} {word.lower()}.', messages.SUCCESS if done else messages.WARNING)

    @admin.action(description='Confirm selected bookings', permissions=['change'])
    def confirm(self, request, queryset):
        self.change_status(request, queryset, [Booking.Status.NEW], Booking.Status.CONFIRMED, 'Confirmed')

    @admin.action(description='Mark selected bookings as completed', permissions=['change'])
    def complete(self, request, queryset):
        self.change_status(request, queryset, [Booking.Status.CONFIRMED], Booking.Status.COMPLETED, 'Completed')

    @admin.action(description='Cancel selected bookings', permissions=['change'])
    def cancel(self, request, queryset):
        self.change_status(request, queryset, [Booking.Status.NEW, Booking.Status.CONFIRMED], Booking.Status.CANCELLED, 'Cancelled')
