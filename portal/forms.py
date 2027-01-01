from datetime import timedelta

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.utils import timezone

from shop.limits import LimitedLogin


class StaffLoginForm(LimitedLogin, AdminAuthenticationForm):
    limit_name = 'staff-login'


class ReportForm(forms.Form):
    EACH = [('day', 'Daily'), ('week', 'Weekly'), ('month', 'Monthly')]

    each = forms.ChoiceField(label='Show', choices=EACH, required=False)
    start = forms.DateField(label='From', widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    end = forms.DateField(label='To', widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))

    def __init__(self, data):
        today = timezone.localdate()
        usual = {'each': 'day', 'start': today - timedelta(days=29), 'end': today}
        super().__init__({name: data.get(name) or value for name, value in usual.items()})

    def clean(self):
        data = super().clean()
        start, end = data.get('start'), data.get('end')
        if start and end:
            if end < start:
                raise forms.ValidationError('The last day cannot be before the first day.')
            if (end - start).days > 3 * 366:
                raise forms.ValidationError('Choose three years or less.')
        return data
