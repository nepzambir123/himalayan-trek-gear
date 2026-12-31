import uuid

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from treks.models import TrekPackage

from . import khalti
from .cart import cart_lines, make_key, quantity_of
from .forms import SORTS, AddForm, CheckoutForm, ProfileForm, ShopFilter, SignupForm
from .models import Category, DeliveryArea, Order, Product, ShopInfo
from .orders import OutOfStock, place_order


def shop_info(request):
    return {'info': ShopInfo.objects.first()}


def active_products():
    return Product.objects.filter(active=True).select_related('category').prefetch_related('images')


def home(request):
    return render(request, 'shop/home.html', {
        'categories': Category.objects.all(),
        'products': active_products().filter(featured=True)[:6],
        'treks': TrekPackage.objects.filter(active=True)[:3],
    })


def shop(request):
    form = ShopFilter(request.GET)
    form.is_valid()  # invalid fields show a message and are left out of the filter
    f = form.cleaned_data
    products = active_products()
    if f.get('q'):
        products = products.filter(Q(name__icontains=f['q']) | Q(description__icontains=f['q']))
    if f.get('category'):
        products = products.filter(category=f['category'])
    if f.get('min_price') is not None:
        products = products.filter(price_npr__gte=f['min_price'])
    if f.get('max_price') is not None:
        products = products.filter(price_npr__lte=f['max_price'])
    products = products.order_by(SORTS.get(f.get('sort'), '-id'), 'id')
    page = Paginator(products, 12).get_page(request.GET.get('page'))
    return render(request, 'shop/shop.html', {'form': form, 'products': page})


def product(request, pk):
    p = get_object_or_404(active_products(), pk=pk)
    return render(request, 'shop/product.html', {'p': p, 'add_form': AddForm(p)})


def cart(request):
    lines = cart_lines(request)
    return render(request, 'shop/cart.html', {'lines': lines, 'subtotal': sum(x['total'] for x in lines)})


@require_POST
def cart_add(request, pk):
    p = get_object_or_404(active_products(), pk=pk)
    form = AddForm(p, request.POST)
    if not form.is_valid():
        return render(request, 'shop/product.html', {'p': p, 'add_form': form})
    data, saved = form.cleaned_data, request.session.get('cart', {})
    if quantity_of(saved, pk) + data['quantity'] > p.stock:
        messages.error(request, f'Only {p.stock} of {p.name} in stock, including any in your cart.')
        return redirect('product', pk=pk)
    key = make_key(pk, data.get('size', ''), data.get('colour', ''))
    saved[key] = saved.get(key, 0) + data['quantity']
    request.session['cart'] = saved
    messages.success(request, f'{p.name} added to your cart.')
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
            messages.error(request, f'Choose a quantity from 1 to {room}.' if room > 0
                           else f'{p.name} is out of stock. Please remove it.')
    request.session['cart'] = saved
    return redirect('cart')


@login_required
def checkout(request):
    lines = cart_lines(request)
    if not lines:
        return redirect('cart')
    subtotal = sum(x['total'] for x in lines)
    fees = {a.pk: a.fee_npr for a in DeliveryArea.objects.filter(active=True)}
    prices = f'{subtotal}|{fees}'  # what the customer was shown
    token = request.session.setdefault('checkout_token', str(uuid.uuid4()))
    form = CheckoutForm(request.POST or None, initial={'name': request.user.get_full_name()})
    if request.method == 'POST' and request.POST.get('prices') != prices:
        messages.error(request, 'Your cart or a price has changed. Check the new total, then order again.')
    elif form.is_valid():
        try:
            order = place_order(request.user, token, lines, form.cleaned_data)
        except OutOfStock as error:
            messages.error(request, f'Sorry, there is not enough {error} left. Please change your cart.')
            return redirect('cart')
        except IntegrityError:  # the same checkout was sent twice
            order = get_object_or_404(Order, token=token, user=request.user)
        request.session['cart'] = {}
        request.session.pop('checkout_token', None)
        messages.success(request, 'Thank you. We have your order.')
        if order.payment_method == Order.Method.KHALTI:
            return go_to_payment(request, order)
        return redirect('order', pk=order.pk)
    return render(request, 'shop/checkout.html', {
        'form': form, 'lines': lines, 'subtotal': subtotal, 'fees': fees, 'prices': prices})


@login_required
def order(request, pk):
    found = get_object_or_404(Order.objects.prefetch_related('items'), pk=pk, user=request.user)
    return render(request, 'shop/order.html', {'order': found})


def go_to_payment(request, order):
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
        messages.success(request, 'Khalti confirmed your payment.')
    elif order.payment_status == Order.Payment.REVIEW:
        messages.error(request, 'We need to check this payment. Please do not pay again.')
    else:
        messages.info(request, 'Khalti has not confirmed a payment yet.')
    return redirect('order', pk=order.pk)


@login_required
@require_POST
def pay(request, pk):
    found = get_object_or_404(Order, pk=pk, user=request.user, payment_method=Order.Method.KHALTI)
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
def account(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if form.is_valid():
        form.save()
        messages.success(request, 'Your details are saved.')
        return redirect('account')
    return render(request, 'shop/account.html', {'form': form, 'orders': request.user.orders.all(),
                                                 'bookings': request.user.bookings.all()})


def signup(request):
    if request.user.is_authenticated:
        return redirect('account')
    form = SignupForm(request.POST or None)
    next_url = request.POST.get('next') or request.GET.get('next', '')
    if form.is_valid():
        login(request, form.save())
        safe = url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure())
        return redirect(next_url if safe else 'account')
    return render(request, 'registration/signup.html', {'form': form, 'next': next_url})
