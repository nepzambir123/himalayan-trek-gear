import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import urlencode
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from shop import customer, invoices, seo
from shop.models import CustomerDetails, ShopInfo
from shop.offers import with_ratings
from shop.views import reviews_of

from . import route
from .emails import tell_customer
from .forms import BookingForm, CalculatorForm, TrekFilter
from .models import Booking, Destination, Facility, Pricing, TrekPackage, total_for
from .weather import forecast


def trek_list(request):
    form = TrekFilter(request.GET)
    form.is_valid()  # invalid fields show a message and are left out of the filter
    f = form.cleaned_data
    found = active_treks()
    if f.get('q'):
        found = found.filter(Q(name__icontains=f['q']) | Q(location__icontains=f['q']) | Q(summary__icontains=f['q']) | Q(destination__name__icontains=f['q']))
    for name, column in (('destination', 'destination'), ('difficulty', 'difficulty'), ('days', 'duration_days__lte'), ('budget', 'price_npr__lte')):
        if f.get(name):
            found = found.filter(**{column: f[name]})
    found = found.order_by(TrekFilter.SORTS.get(f.get('sort'), 'id'), 'id')
    return render(request, 'treks/list.html', {'form': form, 'treks': Paginator(found, 12).get_page(request.GET.get('page'))})


def active_treks():
    return with_ratings(TrekPackage.objects.filter(active=True), 'trek').prefetch_related('facilities')


def destinations(request):
    shown = Prefetch('packages', active_treks(), to_attr='shown')
    found = Destination.objects.filter(active=True).prefetch_related(shown)
    return render(request, 'treks/destinations.html', {'destinations': found, 'others': active_treks().filter(destination=None)})


def destination(request, slug):
    found = get_object_or_404(Destination, slug=slug, active=True)
    return render(request, 'treks/destination.html', {'d': found, 'treks': active_treks().filter(destination=found)})


def calculator(request):
    """Works out a price without booking. The script on the page asks this same view again after each change."""
    first = TrekPackage.objects.filter(active=True).first()
    usual = {'trek': first.pk if first else '', 'pricing': Pricing.PERSON, 'people': 2}
    form = CalculatorForm({**usual, **request.GET.dict()})
    page = {'form': form}
    if form.is_valid():
        t, pricing, people, date = (form.cleaned_data[name] for name in ('trek', 'pricing', 'people', 'date'))
        price = t.price_for(pricing)
        problems = t.problems(pricing, people, date) if price else {'pricing': _('This trek has no group price. Choose the per-person price.')}
        page |= {'t': t, 'price': price, 'is_group': pricing == Pricing.GROUP, 'people': people, 'date': date, 'problems': problems.values(),
                 'total': total_for(pricing, price, people) if price and 'people' not in problems else None,
                 'left': t.places_left(date) if date and not problems else None, 'closures': upcoming_closures(t),
                 'query': urlencode({'pricing': pricing, 'people': people, 'date': date.isoformat() if date else ''})}
    return render(request, 'treks/calculator.html', page)


def weather(request, pk):
    """Loaded after the trek page, so a slow weather service never holds the page up."""
    found = get_object_or_404(TrekPackage, pk=pk, active=True)
    return render(request, 'treks/_weather.html', {'t': found, 'days': forecast(found)})


def upcoming_closures(t):
    return t.closures.filter(ends__gte=timezone.localdate())


def trek(request, pk):
    found = get_object_or_404(TrekPackage.objects.prefetch_related('days', 'gallery', 'facilities').select_related('destination'), pk=pk, active=True)
    return render(request, 'treks/detail.html', {
        't': found, 'route': route.build(found), 'other_days': [d for d in found.days.all() if not d.location_id], 'not_included': Facility.objects.exclude(packages=found), 'closures': upcoming_closures(found),
        **reviews_of(request, found), 'score': found.reviews.filter(status='approved').aggregate(rating=Avg('rating'), count=Count('pk')),
        'structured': seo.trek(request, found)})


def sent_before(token):
    try:
        return Booking.objects.filter(token=token).first()
    except (ValidationError, ValueError):
        return None


def start_form(t, data):
    """A form that is not checked yet. It keeps what was typed when someone picks another trek."""
    pricing = data.get('pricing')
    if pricing not in Pricing.values or not t.price_for(pricing):
        pricing = Pricing.PERSON
    people = data.get('people') or (t.group_size if pricing == Pricing.GROUP else 1)
    return BookingForm(package=t, initial={**data, 'trek': t.pk, 'pricing': pricing, 'people': people, 'token': data.get('token') or uuid.uuid4()})


@never_cache
def book(request, pk):
    t = get_object_or_404(TrekPackage, pk=pk, active=True)
    if not t.bookable:
        messages.info(request, _('This trek is not taking bookings now.'))
        return redirect('trek', pk=pk)
    user = request.user if request.user.is_authenticated else None
    if request.method != 'POST':
        saved = CustomerDetails.objects.filter(user=user).first() if user else None
        form = start_form(t, {'name': user.get_full_name() if user else '', 'email': user.email if user else '', 'phone': saved.phone if saved else '',
                              **{name: request.GET.get(name, '') for name in ('pricing', 'people', 'date')}})
    elif request.POST.get('trek', str(pk)) != str(pk):
        other = request.POST['trek']
        t = get_object_or_404(TrekPackage, pk=other if other.isdecimal() else 0, active=True, bookable=True)
        form = start_form(t, {name: request.POST.get(name, '') for name in BookingForm.base_fields})
    else:
        saved, form = save_booking(request, pk, user)
        if saved:
            return redirect('booking', token=saved.token)
        t = form.package
    return render(request, 'treks/book.html', {'t': t, 'form': form, 'closures': upcoming_closures(t)})


def save_booking(request, pk, user):
    """Returns the booking, or None and the form with its errors."""
    with transaction.atomic():
        # Hold the package, so two people cannot take the last places and the price cannot change half way.
        t = get_object_or_404(TrekPackage.objects.select_for_update(), pk=pk, active=True, bookable=True)
        saved = sent_before(request.POST.get('token'))
        if saved:  # the same form was sent twice
            messages.info(request, _('We already have this booking request.'))
            return saved, None
        form = BookingForm(request.POST, package=t)
        if not form.is_valid():
            return None, form
        data = {name: value for name, value in form.cleaned_data.items() if name != 'trek'}
        price = t.price_for(data['pricing'])
        if request.POST.get('group_price' if data['pricing'] == Pricing.GROUP else 'price') != str(price):
            messages.error(request, _('The price has changed. Check the new total, then book again.'))
            return None, form
        total, info = total_for(data['pricing'], price, data['people']), ShopInfo.objects.first()
        saved = Booking.objects.create(**data, user=user, package=t, package_name=t.name, price_npr=price, total_npr=total,
                                       advance_npr=total * (info.advance_percent if info else 0) // 100)
    emailed = tell_customer(request, saved, 'received')
    messages.success(request, _('Thank you. We have your booking request.')
                     + (' ' + _('We also sent the details to %(email)s.') % {'email': saved.email} if emailed else ''))
    return saved, None


@never_cache
def booking(request, token):
    found = get_object_or_404(Booking.objects.select_related('package', 'guide'), token=token)
    if request.user.is_authenticated and found.user_id == request.user.pk:
        days = found.package.days.select_related('location')
        return customer.page(request, 'account/booking.html', 'bookings', b=found, due=customer.due(found), days=days)
    return render(request, 'treks/booking.html', {'b': found})  # booked without an account: the private address is the key


@never_cache
def booking_invoice(request, token):
    return invoices.reply(request, get_object_or_404(Booking.objects.select_related('package'), token=token))
