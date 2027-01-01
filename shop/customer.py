"""The customer's account: dashboard, bookings, orders, payments, profile and the rest. Everything here shows only their own records."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from treks.models import Booking, Destination, TrekPackage

from . import invoices
from .accounts import next_page
from .forms import PhotoForm, ProfileForm, ReviewForm
from .models import CustomerDetails, Order, Payment, Product, ProfilePhoto, Review, WishlistItem
from .offers import with_ratings

PER_PAGE = 10
OPEN = [Booking.Status.NEW, Booking.Status.CONFIRMED]


def page(request, template, section, **data):
    """Every account page needs the menu's numbers and the customer's name. `section` is the menu line to highlight."""
    me = request.user
    name = me.first_name or (me.email.partition('@')[0] if me.email else me.username)
    return render(request, template, {
        'section': section, 'short_name': name, 'full_name': me.get_full_name() or name,
        'photo': ProfilePhoto.objects.filter(user=me).only('updated_at').first(),
        'unread': me.notifications.filter(read=False).count(), **data})


def bookings_of(user):
    return user.bookings.select_related('package__destination', 'guide').prefetch_related('payments')


def orders_of(user):
    return user.orders.prefetch_related('items__product__images', 'items__product__category', 'payments')


def payments_of(user):
    return Payment.objects.filter(Q(order__user=user) | Q(booking__user=user)).select_related('order', 'booking')


def due(thing):
    """What the customer still has to pay. Nothing once it is cancelled or refunded."""
    if thing.status == 'cancelled' or getattr(thing, 'payment_status', '') == Order.Payment.REFUNDED:
        return 0
    return max(thing.remaining_npr, 0)


def with_due(rows):
    for row in rows:
        row.due_npr, row.number = due(row), invoices.number(row)
    return rows


def pages(request, rows):
    found = Paginator(rows, PER_PAGE).get_page(request.GET.get('page'))
    with_due(found.object_list)
    return found


@never_cache
@login_required
def dashboard(request):
    me, today = request.user, timezone.localdate()
    my_bookings, my_orders = with_due(list(bookings_of(me))), with_due(list(orders_of(me)))
    coming = sorted((b for b in my_bookings if b.status in OPEN and b.date >= today), key=lambda b: b.date)
    return page(
        request, 'account/dashboard.html', 'dashboard', details=CustomerDetails.objects.filter(user=me).first(),
        bookings=my_bookings[:4], orders=my_orders[:4], next_trek=coming[0] if coming else None,
        days_left=(coming[0].date - today).days if coming else None,
        numbers={'bookings': len(my_bookings), 'upcoming': len(coming), 'completed': sum(b.status == Booking.Status.COMPLETED for b in my_bookings),
                 'orders': len(my_orders), 'pending': sum(x.due_npr > 0 for x in [*my_bookings, *my_orders]), 'wishes': me.wishlist.count()})


@never_cache
@login_required
def bookings(request):
    show, today = request.GET.get('show', ''), timezone.localdate()
    found = bookings_of(request.user)
    if show == 'upcoming':
        found = found.filter(status__in=OPEN, date__gte=today).order_by('date', 'id')
    elif show in ('completed', 'cancelled'):
        found = found.filter(status=show)
    else:
        show = ''
    return page(request, 'account/bookings.html', 'bookings', rows=pages(request, found), show=show, filters=[
        ('', _('All')), ('upcoming', _('Upcoming')), ('completed', _('Completed')), ('cancelled', _('Cancelled'))])


@never_cache
@login_required
def orders(request):
    show, found = request.GET.get('show', ''), orders_of(request.user)
    if show == 'open':
        found = found.filter(status__in=[Order.Status.NEW, Order.Status.CONFIRMED])
    elif show in ('delivered', 'cancelled'):
        found = found.filter(status=show)
    else:
        show = ''
    return page(request, 'account/orders.html', 'orders', rows=pages(request, found), show=show, filters=[
        ('', _('All')), ('open', _('On the way')), ('delivered', _('Delivered')), ('cancelled', _('Cancelled'))])


@never_cache
@login_required
def payments(request):
    me = request.user
    owed = [x for x in with_due([*bookings_of(me), *orders_of(me)]) if x.due_npr]
    found = payments_of(me)
    return page(
        request, 'account/payments.html', 'payments', owed=owed, pending_npr=sum(x.due_npr for x in owed),
        paid_npr=sum(p.signed_npr for p in found if p.status == Payment.Status.VERIFIED),
        rows=Paginator(found, PER_PAGE).get_page(request.GET.get('page')))


@never_cache
@login_required
def invoice_list(request):
    me = request.user
    everything = sorted([*bookings_of(me), *orders_of(me)], key=lambda x: x.created_at, reverse=True)
    return page(request, 'account/invoices.html', 'invoices', rows=pages(request, everything))


@never_cache
@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if form.is_valid():
        form.save()
        messages.success(request, _('Your details are saved.'))
        return redirect('profile')
    request.user.refresh_from_db()  # a refused form must not change the name shown on the page
    return page(request, 'account/profile.html', 'profile', form=form, photo_form=PhotoForm())


@never_cache
@login_required
def photo(request):
    """Shows the customer's own photo. Also saves a new one or removes it."""
    me = request.user
    if request.method != 'POST':
        found = ProfilePhoto.objects.filter(user=me).first()
        if not found:
            raise Http404
        return HttpResponse(bytes(found.data), content_type='image/jpeg')
    if 'remove' in request.POST:
        ProfilePhoto.objects.filter(user=me).delete()
        messages.success(request, _('Your photo is removed.'))
        return redirect('profile')
    form = PhotoForm(request.POST, request.FILES)
    if form.is_valid():
        ProfilePhoto.objects.update_or_create(user=me, defaults={'data': form.cleaned_data['photo']})
        messages.success(request, _('Your photo is saved.'))
    else:
        messages.error(request, form.errors['photo'][0])
    return redirect('profile')


@never_cache
@login_required
def wishlist(request):
    from .views import active_products
    me = request.user
    mine = {'wished_by__user': me, 'active': True}
    return page(
        request, 'account/wishlist.html', 'wishlist',
        destinations=Destination.objects.filter(**mine).annotate(treks=Count('packages', filter=Q(packages__active=True), distinct=True)).order_by('-wished_by__id'),
        treks=with_ratings(TrekPackage.objects.filter(**mine), 'trek').order_by('-wished_by__id'),
        products=active_products().filter(wished_by__user=me).order_by('-wished_by__id'))


@login_required
@require_POST
def wish(request, pk, kind):
    thing = get_object_or_404({'product': Product, 'trek': TrekPackage, 'destination': Destination}[kind], pk=pk, active=True)
    saved, new = WishlistItem.objects.get_or_create(user=request.user, **{kind: thing})
    if not new:
        saved.delete()
    messages.success(request, (_('%(name)s is on your wishlist.') if new else _('%(name)s is off your wishlist.')) % {'name': thing.name})
    return redirect(next_page(request) or 'wishlist')


@never_cache
@login_required
def reviews(request):
    me = request.user
    bought = Product.objects.filter(active=True, orderitem__order__user=me, orderitem__order__status=Order.Status.DELIVERED).distinct().prefetch_related('images')
    walked = TrekPackage.objects.filter(active=True, bookings__user=me, bookings__status=Booking.Status.COMPLETED).distinct()
    may = {('product', p.pk): p for p in bought} | {('trek', t.pk): t for t in walked}
    written = list(me.reviews.select_related('product', 'trek'))

    def form(kind, pk, review=None):
        start = {} if review else {'name': me.get_full_name(), 'rating': 5}
        return ReviewForm(instance=review, initial=start, auto_id=f'{kind}-{pk}-%s')

    for r in written:
        r.kind = 'product' if r.product_id else 'trek'
        key = r.kind, r.product_id or r.trek_id
        r.form = form(*key, r) if may.pop(key, None) else None  # only while they may still review it
    waiting = [{'kind': kind, 'thing': thing, 'form': form(kind, pk)} for (kind, pk), thing in may.items()]
    return page(request, 'account/reviews.html', 'reviews', written=written, waiting=waiting)


@never_cache
@login_required
def notifications(request):
    found = request.user.notifications.select_related('order', 'booking', 'payment__order', 'payment__booking', 'review__product', 'review__trek')
    rows = Paginator(found, 20).get_page(request.GET.get('page'))
    reply = page(request, 'account/notifications.html', 'notifications', rows=rows)
    request.user.notifications.filter(pk__in=[n.pk for n in rows], read=False).update(read=True)  # the page above still shows which were new
    return reply


@never_cache
@login_required
def support(request):
    from website.models import Faq
    from website.views import ContactForm, receive
    me, saved = request.user, CustomerDetails.objects.filter(user=request.user).first()
    form = ContactForm(request.POST or None, initial={
        'name': me.get_full_name(), 'email': me.email, 'phone': saved.phone if saved else '', 'subject': request.GET.get('about', '')[:120]})
    if form.is_valid():
        receive(request, form)
        return redirect('support')
    return page(request, 'account/support.html', 'support', form=form, faqs=Faq.objects.filter(active=True)[:6])


@never_cache
@login_required
def preferences(request):
    return page(request, 'account/settings.html', 'settings')
