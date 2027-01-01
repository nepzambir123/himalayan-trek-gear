from datetime import date
from io import BytesIO

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import password_validators_help_text_html, validate_password
from django.core.validators import RegexValidator
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps

from .limits import LimitedLogin
from .models import Category, CustomerDetails, DeliveryArea, Order, Review
from .templatetags.money import npr

SORTS = {'newest': '-id', 'price-low': 'sale_npr', 'price-high': '-sale_npr', 'popular': '-sold', 'rating': F('rating').desc(nulls_last=True)}


class StyledForm:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            select = isinstance(field.widget, forms.Select)
            field.widget.attrs['class'] = 'form-select' if select else 'form-control'


class ShopFilter(StyledForm, forms.Form):
    q = forms.CharField(label=_('Search'), required=False, max_length=80)
    category = forms.ModelChoiceField(Category.objects.all(), required=False, label=_('Category'), empty_label=_('All'))
    min_price = forms.IntegerField(label=_('Lowest price ($)'), required=False, min_value=0, max_value=10_000_000)
    max_price = forms.IntegerField(label=_('Highest price ($)'), required=False, min_value=0, max_value=10_000_000)
    sort = forms.ChoiceField(label=_('Sort by'), required=False, choices=[
        ('newest', _('Newest')), ('popular', _('Most popular')), ('rating', _('Best rated')), ('price-low', _('Low price')), ('price-high', _('High price'))])

    def __init__(self, *args, currency='usd', **kwargs):
        super().__init__(*args, **kwargs)
        if currency == 'npr':
            self.fields['min_price'].label, self.fields['max_price'].label = _('Lowest price (NPR)'), _('Highest price (NPR)')


class AddForm(forms.Form):
    """Sizes and colours come from the product, so other values are refused."""

    def __init__(self, product, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, label, options in (('size', _('Size'), product.size_list), ('colour', _('Colour'), product.colour_list)):
            if options:
                self.fields[name] = forms.ChoiceField(label=label, choices=[('', _('Choose'))] + [(o, o) for o in options])
        self.fields['quantity'] = forms.IntegerField(label=_('Quantity'), min_value=1, max_value=max(product.stock, 1), initial=1)
        for field in self.fields.values():
            select = isinstance(field.widget, forms.Select)
            field.widget.attrs['class'] = 'form-select' if select else 'form-control'


class AreaField(forms.ModelChoiceField):
    def label_from_instance(self, area):
        return f'{area.name} ({npr(area.fee_npr)})'


class CheckoutForm(StyledForm, forms.Form):
    name = forms.CharField(label=_('Full name'), max_length=100)
    phone = forms.CharField(label=_('Mobile number'), max_length=20, widget=forms.TextInput(attrs={'type': 'tel'}),
                            validators=[RegexValidator(r'^(\+977[- ]?)?9\d{9}$', _('Enter a 10-digit mobile number starting with 9.'))])
    area = AreaField(DeliveryArea.objects.filter(active=True), label=_('Delivery area'), empty_label=_('Choose'))
    address = forms.CharField(label=_('Address and nearest landmark'), max_length=250)
    payment = forms.ChoiceField(label=_('Payment'), choices=Order.Method.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        keys = {Order.Method.KHALTI: settings.KHALTI_SECRET_KEY, Order.Method.ESEWA: settings.ESEWA_SECRET_KEY}
        choices = [c for c in Order.Method.choices if keys.get(c[0], True)]
        self.fields['payment'].choices = choices
        if len(choices) == 1:
            del self.fields['payment']


class SignupForm(StyledForm, UserCreationForm):
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ['username', 'email']


class EmailForm(StyledForm, forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={'autocomplete': 'email'}))


class LoginForm(EmailForm):
    password = forms.CharField(strip=False, max_length=72, widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}))


class NewPasswordForm(StyledForm, forms.Form):
    password = forms.CharField(strip=False, max_length=72, validators=[validate_password], help_text=password_validators_help_text_html,
                               widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))


class SupabaseSignupForm(NewPasswordForm, EmailForm):
    field_order = ['email', 'password']


class CustomerLoginForm(StyledForm, LimitedLogin, AuthenticationForm):
    limit_name = 'customer-login'


class ChangePasswordForm(StyledForm, PasswordChangeForm):
    pass


class ReviewForm(StyledForm, forms.ModelForm):
    class Meta:
        model = Review
        fields = ['rating', 'name', 'text']
        labels = {'rating': _('Your rating'), 'name': _('Name to show'), 'text': _('Your review')}
        widgets = {'rating': forms.Select(choices=[(n, '\u2605' * n + '\u2606' * (5 - n)) for n in range(5, 0, -1)]), 'text': forms.Textarea(attrs={'rows': 4})}


def detail(name, label, **options):
    field = CustomerDetails._meta.get_field(name)
    return field.formfield(label=label, validators=field.validators, **options)  # Django leaves these to the model's own form


class ProfileForm(StyledForm, forms.ModelForm):
    SAVED = ('phone', 'birth_date', 'address', 'city', 'country', 'emergency_name', 'emergency_phone')

    email = forms.EmailField(label=_('Email address'))
    phone = detail('phone', _('Phone number'))
    birth_date = detail('birth_date', _('Date of birth (optional)'), widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}))
    address = detail('address', _('Address'))
    city = detail('city', _('City'))
    country = detail('country', _('Country'))
    emergency_name = detail('emergency_name', _('Emergency contact name (optional)'))
    emergency_phone = detail('emergency_phone', _('Emergency contact phone (optional)'))

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']

    def __init__(self, *args, **kwargs):
        saved = CustomerDetails.objects.filter(user=kwargs['instance']).first()
        if saved:
            kwargs['initial'] = {name: getattr(saved, name) for name in self.SAVED}
        super().__init__(*args, **kwargs)
        if settings.SUPABASE_AUTH:  # Supabase owns the email, so it cannot be changed only here
            del self.fields['email']

    def clean_birth_date(self):
        born = self.cleaned_data['birth_date']
        if born and not date(1900, 1, 1) <= born <= timezone.localdate():
            raise forms.ValidationError(_('Enter a real date of birth.'))
        return born

    def save(self, commit=True):
        user = super().save(commit)
        CustomerDetails.objects.update_or_create(user=user, defaults={name: self.cleaned_data[name] for name in self.SAVED})
        return user


class PhotoForm(forms.Form):
    photo = forms.ImageField(label=_('Choose a photo'), widget=forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/jpeg,image/png,image/webp'}))

    def clean_photo(self):
        """A small square JPEG. Saving it again also removes the place and camera details phones hide in photos."""
        upload = self.cleaned_data['photo']
        if upload.size > 4 * 1024 * 1024:
            raise forms.ValidationError(_('Choose a photo smaller than 4 MB.'))
        try:
            upload.seek(0)
            with Image.open(upload, formats=['JPEG', 'PNG', 'WEBP']) as photo:
                if photo.width * photo.height > 50_000_000:
                    raise ValueError
                small = ImageOps.fit(ImageOps.exif_transpose(photo).convert('RGB'), (320, 320))
        except (OSError, ValueError, SyntaxError) as error:
            raise forms.ValidationError(_('We could not read this photo. Try a JPEG or PNG.')) from error
        out = BytesIO()
        small.save(out, 'JPEG', quality=85)
        return out.getvalue()
