import logging

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from shop.forms import StyledForm
from shop.limits import too_many
from shop.models import ShopInfo
from treks.models import Guide

from .models import AboutPage, ContactMessage, Faq, GalleryPhoto, Post, Subscriber, TeamMember


class SubscribeForm(forms.Form):
    email = forms.EmailField()


class ContactForm(StyledForm, forms.ModelForm):
    website = forms.CharField(required=False)  # hidden from people. Only programs fill it in

    class Meta:
        model = ContactMessage
        fields = ['name', 'email', 'phone', 'subject', 'text']
        labels = {'name': _('Full name'), 'email': _('Email address'), 'phone': _('Phone number (optional)'), 'subject': _('Subject'), 'text': _('Your message')}
        widgets = {'text': forms.Textarea(attrs={'rows': 5})}


def about(request):
    return render(request, 'website/about.html', {
        'page': AboutPage.objects.first(), 'team': TeamMember.objects.filter(active=True), 'guides': Guide.objects.filter(active=True, on_website=True)})


def faqs(request):
    return render(request, 'website/faqs.html', {'faqs': Faq.objects.filter(active=True)})


def blog(request):
    found, category, q = Post.live(), request.GET.get('category', ''), request.GET.get('q', '').strip()[:80]
    if category in Post.Category.values:
        found = found.filter(category=category)
    if q:
        found = found.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(body__icontains=q))
    return render(request, 'website/blog.html', {
        'posts': Paginator(found, 9).get_page(request.GET.get('page')), 'categories': Post.Category.choices, 'category': category, 'q': q})


def post(request, slug):
    found = get_object_or_404(Post.live(), slug=slug)
    return render(request, 'website/post.html', {'post': found, 'more': Post.live().exclude(pk=found.pk)[:3]})


def gallery(request):
    found, category = GalleryPhoto.objects.filter(active=True), request.GET.get('category', '')
    if category in GalleryPhoto.Category.values:
        found = found.filter(category=category)
    return render(request, 'website/gallery.html', {
        'photos': Paginator(found, 24).get_page(request.GET.get('page')), 'categories': GalleryPhoto.Category.choices, 'category': category})


def contact(request):
    form = ContactForm(request.POST or None)
    if form.is_valid():
        receive(request, form)
        return redirect('contact')
    return render(request, 'website/contact.html', {'form': form, 'faqs': Faq.objects.filter(active=True)[:6]})


def receive(request, form):
    """Save a checked message, from the contact page or a customer's account."""
    if not form.cleaned_data['website']:
        if too_many('contact', request, 5, 60 * 60):
            messages.error(request, _('You have sent several messages. Please wait an hour or call us.'))
            return
        tell_staff(form.save())
    messages.success(request, _('Thank you. We have your message and will reply soon.'))


def tell_staff(message):
    """The message is already saved for staff in the admin. The email is only a reminder."""
    info = ShopInfo.objects.first()
    if settings.MAIL_READY and info:
        try:
            send_mail('New message from the website', f'{message.name} wrote to you. Read it in the admin under Contact messages.', None, [info.email])
        except Exception:
            logging.getLogger(__name__).exception('Could not email staff')


def robots(request):
    lines = ['User-agent: *', *(f'Disallow: /{x}/' for x in ('admin', 'account', 'cart', 'checkout', 'orders', 'bookings', 'wishlist', 'search')),
             f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}"]
    return HttpResponse('\n'.join(lines), 'text/plain')


@require_POST
def subscribe(request):
    form = SubscribeForm(request.POST)
    if form.is_valid():
        Subscriber.objects.update_or_create(email=form.cleaned_data['email'].lower(), defaults={'active': True})
        messages.success(request, _('Thank you. You are on our newsletter list.'))  # the same for everyone, so nobody can look up emails
    else:
        messages.error(request, _('Please enter a correct email address.'))
    return redirect('home')


def unsubscribe(request, token):
    found = get_object_or_404(Subscriber, token=token)
    if request.method == 'POST':  # a button, because email programs open links by themselves
        Subscriber.objects.filter(pk=found.pk).update(active=False)
        messages.success(request, _('You will not get our newsletter any more.'))
        return redirect('home')
    return render(request, 'website/unsubscribe.html', {'subscriber': found})
