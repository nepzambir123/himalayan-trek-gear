import uuid

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from .forms import BookingForm
from .models import Booking, TrekPackage


def trek_list(request):
    return render(request, 'treks/list.html', {'treks': TrekPackage.objects.filter(active=True)})


def trek(request, pk):
    found = get_object_or_404(TrekPackage.objects.prefetch_related('days'), pk=pk, active=True)
    return render(request, 'treks/detail.html', {'t': found})


@never_cache
def book(request, pk):
    t = get_object_or_404(TrekPackage, pk=pk, active=True)
    user = request.user if request.user.is_authenticated else None
    form = BookingForm(request.POST or None, initial={
        'token': uuid.uuid4(), 'name': user.get_full_name() if user else '', 'email': user.email if user else ''})
    if request.method == 'POST' and request.POST.get('price') != str(t.price_npr):
        messages.error(request, 'The price has changed. Check the new total, then book again.')
    elif form.is_valid():
        try:
            with transaction.atomic():
                saved = Booking.objects.create(
                    **form.cleaned_data, user=user, package=t, package_name=t.name,
                    price_npr=t.price_npr, total_npr=t.price_npr * form.cleaned_data['people'])
            messages.success(request, 'Thank you. We have your booking request.')
        except IntegrityError:  # the same form was sent twice
            saved = get_object_or_404(Booking, token=form.cleaned_data['token'])
            messages.info(request, 'We already have this booking request.')
        return redirect('booking', token=saved.token)
    return render(request, 'treks/book.html', {'t': t, 'form': form})


@never_cache
def booking(request, token):
    return render(request, 'treks/booking.html', {'b': get_object_or_404(Booking, token=token)})
