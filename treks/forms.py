from datetime import timedelta

from django import forms
from django.core.validators import RegexValidator
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from shop.forms import StyledForm

from .models import Destination, Pricing, TrekPackage


class TrekFilter(StyledForm, forms.Form):
    SORTS = {'price-low': 'price_npr', 'price-high': '-price_npr', 'short': 'duration_days', 'long': '-duration_days'}

    q = forms.CharField(label=_('Search'), required=False, max_length=80, widget=forms.TextInput(attrs={'placeholder': _('Everest, Mustang...')}))
    destination = forms.ModelChoiceField(Destination.objects.filter(active=True), label=_('Region'), required=False, empty_label=_('All'), to_field_name='slug')
    difficulty = forms.ChoiceField(label=_('Difficulty'), required=False, choices=[('', _('All')), *TrekPackage.Difficulty.choices])
    days = forms.IntegerField(label=_('Most days'), required=False, min_value=1, max_value=60)
    budget = forms.IntegerField(label=_('Highest price per person (NPR)'), required=False, min_value=1, max_value=10_000_000)
    sort = forms.ChoiceField(label=_('Sort by'), required=False, choices=[
        ('', _('Recommended')), ('price-low', _('Low price')), ('price-high', _('High price')), ('short', _('Shortest')), ('long', _('Longest'))])


class CalculatorForm(StyledForm, forms.Form):
    trek = forms.ModelChoiceField(TrekPackage.objects.filter(active=True), label=_('Trekking destination'), empty_label=None)
    pricing = forms.ChoiceField(label=_('Price type'), choices=Pricing.choices)
    people = forms.IntegerField(label=_('Number of trekkers'), min_value=1, max_value=50)
    date = forms.DateField(label=_('Start date'), required=False, widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['date'].widget.attrs['min'] = (timezone.localdate() + timedelta(days=1)).isoformat()

    def clean_date(self):
        return check_date(self.cleaned_data['date'])


def check_date(date):
    today = timezone.localdate()
    if date and not today < date <= today + timedelta(days=730):
        raise forms.ValidationError(_('Choose a date from tomorrow up to two years ahead.'))
    return date


class BookingForm(StyledForm, forms.Form):
    trek = forms.ModelChoiceField(TrekPackage.objects.none(), label=_('Trekking destination'), empty_label=None, required=False)
    pricing = forms.ChoiceField(label=_('Choose a price'), widget=forms.RadioSelect)
    people = forms.IntegerField(label=_('Number of trekkers'), min_value=1, max_value=50)
    date = forms.DateField(label=_('Preferred start date'), widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    name = forms.CharField(label=_('Full name'), max_length=100, widget=forms.TextInput(attrs={'autocomplete': 'name'}))
    email = forms.EmailField(label=_('Email address'), widget=forms.EmailInput(attrs={'autocomplete': 'email'}))
    phone = forms.CharField(label=_('Phone number'), max_length=20, widget=forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel'}),
                            validators=[RegexValidator(r'^\+?\d[\d -]{6,18}$', _('Enter a valid phone number.'))])
    special_requests = forms.CharField(label=_('Special requests (optional)'), required=False, max_length=1000, widget=forms.Textarea(attrs={
        'rows': 3, 'placeholder': _('Food needs, allergies, health or anything else we should know')}))
    token = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, package, **kwargs):
        super().__init__(*args, **kwargs)
        self.package = package
        self.fields['trek'].queryset = TrekPackage.objects.filter(active=True, bookable=True)
        self.fields['pricing'].choices = [c for c in Pricing.choices if package.price_for(c[0])]
        self.fields['pricing'].widget.attrs['class'] = 'form-check-input'
        self.fields['date'].widget.attrs['min'] = (timezone.localdate() + timedelta(days=1)).isoformat()

    def clean_date(self):
        return check_date(self.cleaned_data['date'])

    def clean(self):
        data = super().clean()
        if all(data.get(x) for x in ('pricing', 'people', 'date')):
            for field, why in self.package.problems(data['pricing'], data['people'], data['date']).items():
                self.add_error(field, why)
        return data
