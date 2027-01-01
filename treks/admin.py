from django import forms
from django.contrib import admin, messages
from django.db import models, transaction
from django.db.models import Count, F
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from shop import notices
from shop.admin import InvoiceMixin, PaymentInline
from shop.admin_display import PortalAdmin, ReadOnlyInline, badge, thumbnail
from shop.templatetags.money import npr

from .emails import tell_customer
from . import route
from .models import (Booking, Closure, Destination, Facility, Guide, GuideLeave, ItineraryDay, ItineraryImage, TrekImage, TrekkingLocation,
                     TrekPackage, total_for)


class DayForm(forms.ModelForm):
    trail_file = forms.FileField(label='Trail line (GPX file)', required=False, help_text='Optional. Draws the exact trail on the map instead of a straight line')

    def _get_validation_exclusions(self):
        # DayFormSet checks the day numbers together, so that two days can swap.
        return super()._get_validation_exclusions() | {'day'}

    def clean_trail_file(self):
        upload = self.cleaned_data['trail_file']
        if not upload:
            return None
        try:
            return [['walk', route.read_gpx(upload)]]
        except ValueError as problem:
            raise forms.ValidationError(str(problem))

    def save(self, commit=True):
        if self.cleaned_data.get('trail_file'):
            self.instance.trail = self.cleaned_data['trail_file']
        return super().save(commit)


class DayFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        seen = set()
        for form in self.forms:
            data = getattr(form, 'cleaned_data', None) or {}
            day = data.get('day')
            if day and not data.get('DELETE'):
                if day in seen:
                    form.add_error('day', 'Another entry already has this day number.')
                seen.add(day)

    def save(self, commit=True):
        # Move the changed days out of the way first, so new numbers never meet old ones.
        moving = [f.instance.pk for f in self.initial_forms if f.has_changed()]
        ItineraryDay.objects.filter(pk__in=moving).update(day=F('day') + 1000)
        return super().save(commit)


class DayInline(admin.StackedInline):
    model = ItineraryDay
    form, formset = DayForm, DayFormSet
    extra = 0
    verbose_name, verbose_name_plural = 'itinerary day', 'Daily itinerary'
    fields = [('day', 'title'), ('location', 'starts_from', 'travel'), ('distance_km', 'walking_hours'), 'activities', 'trail_file']
    formfield_overrides = {models.TextField: {'widget': forms.Textarea(attrs={'rows': 2})}}

    def get_formset(self, request, obj=None, **kwargs):
        self.package = obj
        return super().get_formset(request, obj, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name in ('location', 'starts_from'):
            kwargs['queryset'] = TrekkingLocation.objects.filter(package=self.package)  # never another trek's places
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class PlaceInline(admin.TabularInline):
    model = TrekkingLocation
    extra = 0
    show_change_link = True
    verbose_name, verbose_name_plural = 'place', 'Places on the map (save, then press Change on a place to add its photos)'
    fields = ['name', 'latitude', 'longitude', 'altitude_m']


class ItineraryImageInline(admin.TabularInline):
    model = ItineraryImage
    extra = 3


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
    inlines = [PlaceInline, DayInline, ClosureInline, TrekImageInline]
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


@admin.register(TrekkingLocation)
class TrekkingLocationAdmin(PortalAdmin):
    inlines = [ItineraryImageInline]
    list_display = ['photo', 'name', 'package', 'altitude_m', 'on_days', 'number_of_photos']
    list_display_links = ['name']
    list_filter = ['package']
    list_select_related = ['package']
    search_fields = ['name', 'package__name']
    fieldsets = [
        (None, {'fields': ['package', 'name', 'altitude_m', 'description', 'accommodation']}),
        ('Map position', {'fields': ['latitude', 'longitude'], 'classes': ['map-position'],
                          'description': 'Click the map or drag the marker to set the position.'}),
    ]

    class Media:
        css = {'all': ['vendor/leaflet/leaflet.css']}
        js = ['vendor/leaflet/leaflet.js', 'js/map-picker.js']

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('photos', 'days')

    def get_readonly_fields(self, request, obj=None):
        return ['package'] if obj else []  # its days belong to the same trek

    @admin.display(description='Photo')
    def photo(self, place):
        photos = place.photos.all()
        return thumbnail(photos[0].image if photos else None)

    @admin.display(description='Days')
    def on_days(self, place):
        return ', '.join(str(d.day) for d in place.days.all()) or 'Passed on the way'

    @admin.display(description='Photos')
    def number_of_photos(self, place):
        return len(place.photos.all())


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
        if 'status' in form.changed_data and obj.status != Booking.Status.NEW:
            notices.tell(f'booking_{obj.status}', booking=obj)
        elif {'date', 'people', 'guide'} & set(form.changed_data) and obj.status in (Booking.Status.NEW, Booking.Status.CONFIRMED):
            notices.tell('booking_changed', booking=obj)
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
            notices.tell(f'booking_{new}', booking=booking)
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
