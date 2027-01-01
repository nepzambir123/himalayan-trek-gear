"""Log in, sign up and password reset. Supabase checks passwords and emails; Django keeps the visit.

Without Supabase keys the site uses Django's own accounts. Staff always log in at /admin/ with a Django account.
"""
import base64
import hashlib
import secrets
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash, views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables

from .forms import ChangePasswordForm, CustomerLoginForm, EmailForm, LoginForm, NewPasswordForm, SignupForm, SupabaseSignupForm
from .supabase import SupabaseError, auth

ERRORS = {
    'invalid_credentials': 'That email and password do not match.',
    'email_not_confirmed': 'Please open the link in the email we sent you, then log in.',
    'user_already_exists': 'You already have an account. Please log in.',
    'weak_password': 'Please choose a longer password that is harder to guess.',
    'same_password': 'Please choose a password you have not used here before.',
    'email_address_invalid': 'Please check your email address.',
    'over_request_rate_limit': 'Too many tries. Please wait a few minutes.',
    'over_email_send_rate_limit': 'We cannot send more emails right now. Please try again in an hour.',
}


def explain(error):
    return ERRORS.get(error.code, 'Something went wrong. Please try again soon.')


def next_page(request):
    url = request.POST.get('next') or request.GET.get('next', '')
    return url if url_has_allowed_host_and_scheme(url, {request.get_host()}, request.is_secure()) else ''


def customer(data):
    """Find or make the Django user for a Supabase user.

    They are matched by Supabase ID and never by email, so nobody can take over an older or staff account.
    """
    try:
        name, email = f"customer-{uuid.UUID(data['id'])}", data['email']
    except (KeyError, TypeError, ValueError) as error:
        raise SupabaseError from error
    user, created = User.objects.get_or_create(username=name, defaults={'email': email})
    if created:
        user.set_unusable_password()
    user.email = email
    user.save()
    return user


def enter(request, data):
    user = customer(data)
    if not user.is_active:
        raise SupabaseError('invalid_credentials')
    login(request, user, 'django.contrib.auth.backends.ModelBackend')
    return user


def email_link(request, purpose, after=''):
    """Prepare an emailed link that works only in this browser. Returns the address and data Supabase needs."""
    verifier = secrets.token_urlsafe(48)
    request.session['email_link'] = {'verifier': verifier, 'purpose': purpose, 'next': after}
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    query = urlencode({'redirect_to': request.build_absolute_uri(reverse('confirm'))})
    return query, {'code_challenge': challenge, 'code_challenge_method': 's256'}


@sensitive_post_parameters()
@never_cache
def log_in(request):
    if not settings.SUPABASE_AUTH:
        return views.LoginView.as_view(redirect_authenticated_user=True, authentication_form=CustomerLoginForm)(request)
    if request.user.is_authenticated:
        return redirect('account')
    form = LoginForm(request.POST or None)
    if form.is_valid():
        try:
            enter(request, auth('POST', 'token?grant_type=password', form.cleaned_data).get('user'))
            return redirect(next_page(request) or 'account')
        except SupabaseError as error:
            form.add_error(None, explain(error))
    return render(request, 'registration/login.html', {'form': form, 'next': next_page(request), 'can_reset': True})


@sensitive_post_parameters()
@never_cache
def sign_up(request):
    if request.user.is_authenticated:
        return redirect('account')
    after = next_page(request)
    form = (SupabaseSignupForm if settings.SUPABASE_AUTH else SignupForm)(request.POST or None)
    if form.is_valid():
        if not settings.SUPABASE_AUTH:
            login(request, form.save())
            return redirect(after or 'account')
        try:
            query, proof = email_link(request, 'signup', after)
            answer = auth('POST', f'signup?{query}', {**form.cleaned_data, **proof})
            if answer.get('access_token'):  # email confirmation is switched off in Supabase
                enter(request, answer.get('user'))
                return redirect(after or 'account')
            messages.success(request, 'Check your email and open the link to finish. If you already have an account, log in.')
            return redirect(reverse('login') + (f'?{urlencode({"next": after})}' if after else ''))
        except SupabaseError as error:
            form.add_error(None, explain(error))
    return render(request, 'registration/signup.html', {'form': form, 'next': after})


@never_cache
def confirm(request):
    """Customers land here from the links in Supabase emails."""
    if not settings.SUPABASE_AUTH:
        raise Http404
    link, code = request.session.pop('email_link', None), request.GET.get('code')
    if not code:
        messages.error(request, 'That link has expired or was already used. Please try again.')
        return redirect('login')
    if not link:  # opened in another browser; Supabase has still confirmed the email
        messages.info(request, 'Your email is confirmed. Please log in. To reset a password, open the link in the browser where you asked for it.')
        return redirect('login')
    try:
        answer = auth('POST', 'token?grant_type=pkce', {'auth_code': code, 'code_verifier': link['verifier']})
        if link['purpose'] == 'reset':
            request.session['reset_token'] = answer.get('access_token', '')
            return redirect('new_password')
        enter(request, answer.get('user'))
    except SupabaseError:
        messages.error(request, 'We could not use that link. Please log in, or ask for a new one.')
        return redirect('login')
    messages.success(request, 'Your account is ready.')
    return redirect(link['next'] or 'account')


@never_cache
def forgot_password(request):
    if not settings.SUPABASE_AUTH:
        raise Http404
    form = EmailForm(request.POST or None)
    if form.is_valid():
        try:
            query, proof = email_link(request, 'reset')
            auth('POST', f'recover?{query}', {**form.cleaned_data, **proof})
            messages.success(request, 'If that email has an account, a link is on its way. Open it in this browser.')
            return redirect('login')
        except SupabaseError as error:
            form.add_error(None, explain(error))
    return render(request, 'registration/password.html', {'form': form, 'title': 'Reset your password', 'button': 'Email me a link'})


@sensitive_post_parameters()
@sensitive_variables('token')
@never_cache
def new_password(request):
    token = request.session.get('reset_token')
    if not settings.SUPABASE_AUTH or not token:
        return redirect('login')
    form = NewPasswordForm(request.POST or None)
    if form.is_valid():
        try:
            user = customer(auth('PUT', 'user', form.cleaned_data, token))
            del request.session['reset_token']
            user.set_unusable_password()  # a new random value, which logs out every other device
            user.save()
            messages.success(request, 'Your password is changed. Please log in.')
            return redirect('login')
        except SupabaseError as error:
            form.add_error(None, explain(error))
    return render(request, 'registration/password.html', {'form': form, 'title': 'Choose a new password', 'button': 'Save password'})


@sensitive_post_parameters()
@never_cache
@login_required
def change_password(request):
    """With Supabase login, customers use the emailed link instead, because their password is not kept here."""
    if settings.SUPABASE_AUTH:
        return redirect('forgot_password')
    form = ChangePasswordForm(request.user, request.POST or None)
    if form.is_valid():
        update_session_auth_hash(request, form.save())
        messages.success(request, _('Your password is changed.'))
        return redirect('account')
    return render(request, 'registration/password.html', {'form': form, 'title': _('Change password'), 'button': _('Save password')})
