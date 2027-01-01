import uuid
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.functional import SimpleLazyObject
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from treks.models import Destination, TrekPackage
from website.models import Banner, Post, Testimonial

from . import esewa, invoices, khalti, seo
from .accounts import next_page
from .cart import cart_coupon, cart_lines, make_key, quantity_of
from .forms import SORTS, AddForm, CheckoutForm, ProfileForm, ReviewForm, ShopFilter
from .models import USD_RATE, Category, Coupon, CustomerDetails, DeliveryArea, Offer, Order, Payment, Product, Review, ShopInfo, WishlistItem
from .offers import with_ratings
from .orders import CouponProblem, OutOfStock, place_order


def shop_info(request):
    """For every template. `currency` is empty until the visitor chooses one."""
    info = ShopInfo.objects.first()
    return {
        'info': info, 'usd_rate': info.usd_rate if info else USD_RATE, 'currency': request.session.get('currency', ''),
        'notice': SimpleLazyObject(lambda: Banner.live(Banner.Place.NOTICE).first()),
        'wished': SimpleLazyObject(lambda: set(request.user.wishlist.values_list('product_id', flat=True)) if request.user.is_authenticated else set())}


@require_POST
def set_currency(request):
    if request.POST.get('currency') in ('usd', 'npr'):
        request.session['currency'] = request.POST['currency']
    return redirect(next_page(request) or 'home')


def active_products():
    return Product.objects.filter(active=True).with_offers().with_popularity().select_related('category').prefetch_related('images')


def home(request):
    best = list(active_products().filter(sold__gt=0).order_by('-sold', 'id')[:6])
    real = len(best) >= 3  # with fewer real sales the section says "Featured gear"
    reviews = Review.objects.filter(status=Review.Status.APPROVED).select_related('product', 'trek')[:6]
    return render(request, 'shop/home.html', {
        'categories': Category.objects.all(),
        'products': best if real else active_products().filter(featured=True)[:6],
        'best_selling': real,
        'destinations': Destination.objects.filter(active=True, packages__active=True).distinct()[:5],
        'treks': with_ratings(TrekPackage.objects.filter(active=True), 'trek').order_by('-featured', 'id').prefetch_related('facilities')[:3],
        'difficulties': TrekPackage.Difficulty.choices,
        'reviews': reviews,
        'hero': Banner.live(Banner.Place.HERO).first(),
        'promos': Banner.live(Banner.Place.PROMO)[:3],
        'offers': Offer.live()[:3],
        'testimonials': Testimonial.objects.filter(active=True)[:3],
        'posts': Post.live()[:3],
    })


def shop(request):
    chosen = request.session.get('currency', '')
    form = ShopFilter(request.GET, currency=chosen)
    form.is_valid()  # invalid fields show a message and are left out of the filter
    f = form.cleaned_data
    products = active_products()
    # Prices in dollars show as whole numbers, so match what the customer sees.
    rate, half = (1, 0) if chosen == 'npr' else (shop_info(request)['usd_rate'], Decimal('0.5'))
    if f.get('q'):
        products = products.filter(Q(name__icontains=f['q']) | Q(description__icontains=f['q']))
    if f.get('category'):
        products = products.filter(category=f['category'])
    if f.get('min_price') is not None:
        products = products.filter(sale_npr__gte=(f['min_price'] - half) * rate)
    if f.get('max_price') is not None:
        products = products.filter(**{'sale_npr__lt' if half else 'sale_npr__lte': (f['max_price'] + half) * rate})
    products = products.order_by(SORTS.get(f.get('sort'), '-id'), 'id')
    page = Paginator(products, 12).get_page(request.GET.get('page'))
    return render(request, 'shop/shop.html', {'form': form, 'products': page, 'categories': Category.objects.all(), 'chosen': f.get('category')})


def product(request, pk):
    p = get_object_or_404(active_products(), pk=pk)
    return render(request, 'shop/product.html', product_page(request, p, AddForm(p)))


def product_page(request, p, form):
    return {'p': p, 'add_form': form, **reviews_of(request, p), 'structured': seo.product(request, p),
            'similar': active_products().filter(category=p.category_id).exclude(pk=p.pk)[:3]}


def reviews_of(request, thing):
    """The approved reviews, and a form if this visitor may write one."""
    may, mine = Review.allowed(request.user, thing), None
    if may:
        mine = thing.reviews.filter(user=request.user).first()
    return {'reviews': thing.reviews.filter(status=Review.Status.APPROVED)[:30], 'my_review': mine,
            'review_form': ReviewForm(instance=mine, initial={} if mine else {'name': request.user.get_full_name(), 'rating': 5}) if may else None}


@login_required
@require_POST
def write_review(request, pk, kind):
    thing = get_object_or_404(Product if kind == 'product' else TrekPackage, pk=pk, active=True)
    if not Review.allowed(request.user, thing):
        messages.error(request, _('You can write a review after your order is delivered or your trek is completed.'))
        return redirect(kind, pk=pk)
    mine = thing.reviews.filter(user=request.user).first() or Review(user=request.user, **{kind: thing})
    form = ReviewForm(request.POST, instance=mine)
    if form.is_valid():
        mine.status = Review.Status.PENDING  # an edited review is checked again
        form.save()
        messages.success(request, _('Thank you. Your review will show after our team has checked it.'))
    else:
        messages.error(request, _('Please give a rating, a name and a few words.'))
    return redirect(kind, pk=pk)


@login_required
def wishlist(request):
    return render(request, 'shop/wishlist.html', {'products': active_products().filter(wished_by__user=request.user).order_by('-wished_by__id')})


@login_required
@require_POST
def wish(request, pk):
    p = get_object_or_404(Product, pk=pk, active=True)
    saved, new = WishlistItem.objects.get_or_create(user=request.user, product=p)
    if not new:
        saved.delete()
    messages.success(request, (_('%(name)s is on your wishlist.') if new else _('%(name)s is off your wishlist.')) % {'name': p.name})
    return redirect(next_page(request) or 'wishlist')


def cart(request):
    lines = cart_lines(request)
    subtotal = sum(x['total'] for x in lines)
    coupon, discount, why = cart_coupon(request, subtotal)
    return render(request, 'shop/cart.html', {'lines': lines, 'subtotal': subtotal, 'coupon': coupon, 'coupon_problem': why,
                                              'discount': discount, 'after_discount': subtotal - discount})


@require_POST
def coupon(request):
    request.session.pop('coupon', None)
    code = request.POST.get('code', '').strip().upper()[:20]
    if 'remove' not in request.POST:
        if Coupon.objects.filter(code=code).exists():
            request.session['coupon'] = code  # the cart page says so if it cannot be used
        else:
            messages.error(request, _('We do not know that coupon code.'))
    return redirect('cart')


@require_POST
def cart_add(request, pk):
    p = get_object_or_404(active_products(), pk=pk)
    form = AddForm(p, request.POST)
    if not form.is_valid():
        return render(request, 'shop/product.html', product_page(request, p, form))
    data, saved = form.cleaned_data, request.session.get('cart', {})
    if quantity_of(saved, pk) + data['quantity'] > p.stock:
        messages.error(request, _('Only %(stock)s of %(name)s in stock, including any in your cart.') % {'stock': p.stock, 'name': p.name})
        return redirect('product', pk=pk)
    key = make_key(pk, data.get('size', ''), data.get('colour', ''))
    saved[key] = saved.get(key, 0) + data['quantity']
    request.session['cart'] = saved
    messages.success(request, _('%(name)s added to your cart.') % {'name': p.name})
    return redirect('cart')


@require_POST
def cart_update(request):
    key, saved = request.POST.get('key'), request.session.get('cart', {})
    line = next((x for x in cart_lines(request) if x['key'] == key), None)
    if line and 'remove' in request.POST:
        del saved[key]
    elif line:
        p, wanted = line['product'], request.POST.get('quantity', '')
        room = p.stock - quantity_of(saved, p.pk, skip=key)
        if wanted.isdecimal() and len(wanted) < 7 and 1 <= int(wanted) <= room:
            saved[key] = int(wanted)
        else:
            messages.error(request, _('Choose a quantity from 1 to %(most)s.') % {'most': room} if room > 0
                           else _('%(name)s is out of stock. Please remove it.') % {'name': p.name})
    request.session['cart'] = saved
    return redirect('cart')


@login_required
def checkout(request):
    lines = cart_lines(request)
    if not lines:
        return redirect('cart')
    subtotal = sum(x['total'] for x in lines)
    coupon, discount = cart_coupon(request, subtotal)[:2]
    fees = {a.pk: a.fee_npr for a in DeliveryArea.objects.filter(active=True)}
    prices = f'{subtotal}|{discount}|{fees}'  # what the customer was shown
    token = request.session.setdefault('checkout_token', str(uuid.uuid4()))
    saved = CustomerDetails.objects.filter(user=request.user).first() or CustomerDetails()
    form = CheckoutForm(request.POST or None, initial={'name': request.user.get_full_name(), 'phone': saved.phone, 'address': saved.address})
    if request.method == 'POST' and request.POST.get('prices') != prices:
        messages.error(request, _('Your cart or a price has changed. Check the new total, then order again.'))
    elif form.is_valid():
        try:
            order = place_order(request.user, token, lines, form.cleaned_data, coupon)
        except CouponProblem as error:
            messages.error(request, str(error))
            return redirect('cart')
        except OutOfStock as error:
            messages.error(request, _('Sorry, there is not enough %(name)s left. Please change your cart.') % {'name': error})
            return redirect('cart')
        except IntegrityError:  # the same checkout was sent twice
            order = get_object_or_404(Order, token=token, user=request.user)
        request.session['cart'] = {}
        request.session.pop('checkout_token', None)
        request.session.pop('coupon', None)
        messages.success(request, _('Thank you. We have your order.'))
        if order.payment_method != Order.Method.COD:
            return go_to_payment(request, order)
        return redirect('order', pk=order.pk)
    return render(request, 'shop/checkout.html', {
        'form': form, 'lines': lines, 'subtotal': subtotal - discount, 'coupon': coupon, 'discount': discount,
        'fees': fees, 'prices': prices})


@login_required
def order(request, pk):
    found = get_object_or_404(Order.objects.prefetch_related('items'), pk=pk, user=request.user)
    return render(request, 'shop/order.html', {'order': found})


@login_required
def order_invoice(request, pk):
    return TemplateResponse(request, 'portal/invoice.html', invoices.context(get_object_or_404(Order, pk=pk, user=request.user)))


def go_to_payment(request, order):
    if order.payment_method == Order.Method.ESEWA:
        try:
            fields = esewa.start(order, request.build_absolute_uri(reverse('esewa_return', args=[order.pk])))
        except esewa.EsewaError:
            messages.error(request, 'We could not reach eSewa. Your order is saved. Please try paying again soon.')
            return redirect('order', pk=order.pk)
        if fields:
            return render(request, 'shop/esewa.html', {'order': order, 'fields': fields, 'address': esewa.FORM})
        return payment_result(request, order)
    try:
        url = khalti.start(order, request.build_absolute_uri(reverse('khalti_return')), request.build_absolute_uri('/'))
    except khalti.KhaltiError:
        messages.error(request, 'We could not reach Khalti. Your order is saved. Please try paying again soon.')
        return redirect('order', pk=order.pk)
    if url:
        return redirect(url)
    return payment_result(request, order)


def payment_result(request, order):
    order.refresh_from_db()
    if order.payment_status == Order.Payment.PAID:
        messages.success(request, f'{order.get_payment_method_display()} confirmed your payment.')
    elif order.payment_status == Order.Payment.REVIEW:
        messages.error(request, 'We need to check this payment. Please do not pay again.')
    else:
        messages.info(request, f'{order.get_payment_method_display()} has not confirmed a payment yet.')
    return redirect('order', pk=order.pk)


@login_required
@require_POST
def pay(request, pk):
    found = get_object_or_404(Order, pk=pk, user=request.user)
    return go_to_payment(request, found) if found.can_pay else redirect('order', pk=pk)


@login_required
def khalti_return(request):
    # The address only says which payment to check. Khalti's server decides if it is paid.
    found = get_object_or_404(Order, pidx=request.GET.get('pidx', ''), user=request.user)
    try:
        khalti.check(found)
    except khalti.KhaltiError:
        messages.error(request, 'We could not check your payment yet. Please do not pay again. Try the button below soon.')
        return redirect('order', pk=found.pk)
    return payment_result(request, found)


@login_required
def esewa_return(request, pk):
    # What eSewa puts in the address is ignored. Its server decides if the order is paid.
    found = get_object_or_404(Order.objects.exclude(esewa_uuid=None), pk=pk, user=request.user)
    try:
        esewa.check(found)
    except esewa.EsewaError:
        messages.error(request, 'We could not check your payment yet. Please do not pay again. Try the button below soon.')
        return redirect('order', pk=found.pk)
    return payment_result(request, found)


@login_required
def account(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if form.is_valid():
        form.save()
        messages.success(request, _('Your details are saved.'))
        return redirect('account')
    me = request.user
    return render(request, 'shop/account.html', {
        'form': form, 'orders': me.orders.all(), 'bookings': me.bookings.all(), 'wishes': me.wishlist.count(),
        'payments': Payment.objects.filter(Q(order__user=me) | Q(booking__user=me)).select_related('order', 'booking')})


def search(request):
    """Looks through treks, gear and blog posts at once."""
    q = request.GET.get('q', '').strip()[:80]
    found = {'q': q}
    if q:
        def match(*names):
            wanted = Q()
            for name in names:
                wanted |= Q(**{f'{name}__icontains': q})
            return wanted
        found |= {
            'treks': with_ratings(TrekPackage.objects.filter(match('name', 'location', 'summary', 'destination__name'), active=True), 'trek').prefetch_related('facilities')[:9],
            'products': active_products().filter(match('name', 'description', 'category__name'))[:9],
            'posts': Post.live().filter(match('title', 'summary', 'body'))[:9]}
    return render(request, 'website/search.html', found)
