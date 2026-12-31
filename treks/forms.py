from datetime import timedelta

from django import forms
from django.core.validators import RegexValidator
from django.utils import timezone

from shop.forms import StyledForm


class BookingForm(StyledForm, forms.Form):
    name = forms.CharField(label='Full name', max_length=100)
    email = forms.EmailField()
    phone = forms.CharField(label='Phone number', max_length=20, widget=forms.TextInput(attrs={'type': 'tel'}),
                            validators=[RegexValidator(r'^\+?\d[\d -]{6,18}$', 'Enter a valid phone number.')])
    people = forms.IntegerField(label='Number of people', min_value=1, max_value=20, initial=1)
    date = forms.DateField(label='Preferred date', widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    token = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['date'].widget.attrs['min'] = (timezone.localdate() + timedelta(days=1)).isoformat()

    def clean_date(self):
        date, today = self.cleaned_data['date'], timezone.localdate()
        if not today < date <= today + timedelta(days=730):
            raise forms.ValidationError('Choose a date from tomorrow up to two years ahead.')
        return date
