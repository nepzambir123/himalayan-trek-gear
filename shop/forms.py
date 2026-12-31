from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.validators import RegexValidator

from .models import Category, DeliveryArea, Order
from .templatetags.money import npr

SORTS = {'newest': '-id', 'price-low': 'price_npr', 'price-high': '-price_npr'}


class StyledForm:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            select = isinstance(field.widget, forms.Select)
            field.widget.attrs['class'] = 'form-select' if select else 'form-control'


class ShopFilter(StyledForm, forms.Form):
    q = forms.CharField(label='Search', required=False, max_length=80)
    category = forms.ModelChoiceField(Category.objects.all(), required=False, empty_label='All')
    min_price = forms.IntegerField(label='Lowest price (NPR)', required=False, min_value=0, max_value=10_000_000)
    max_price = forms.IntegerField(label='Highest price (NPR)', required=False, min_value=0, max_value=10_000_000)
    sort = forms.ChoiceField(label='Sort by', required=False, choices=[
        ('newest', 'Newest'), ('price-low', 'Low price'), ('price-high', 'High price')])


class AddForm(forms.Form):
    """Sizes and colours come from the product, so other values are refused."""

    def __init__(self, product, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, options in (('size', product.size_list), ('colour', product.colour_list)):
            if options:
                self.fields[name] = forms.ChoiceField(choices=[('', 'Choose')] + [(o, o) for o in options])
        self.fields['quantity'] = forms.IntegerField(min_value=1, max_value=max(product.stock, 1), initial=1)
        for field in self.fields.values():
            select = isinstance(field.widget, forms.Select)
            field.widget.attrs['class'] = 'form-select' if select else 'form-control'


class AreaField(forms.ModelChoiceField):
    def label_from_instance(self, area):
        return f'{area.name} ({npr(area.fee_npr)})'


class CheckoutForm(StyledForm, forms.Form):
    name = forms.CharField(label='Full name', max_length=100)
    phone = forms.CharField(label='Mobile number', max_length=20, widget=forms.TextInput(attrs={'type': 'tel'}),
                            validators=[RegexValidator(r'^(\+977[- ]?)?9\d{9}$', 'Enter a 10-digit mobile number starting with 9.')])
    area = AreaField(DeliveryArea.objects.filter(active=True), label='Delivery area', empty_label='Choose')
    address = forms.CharField(label='Address and nearest landmark', max_length=250)
    payment = forms.ChoiceField(label='Payment', choices=Order.Method.choices)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not settings.KHALTI_SECRET_KEY:
            del self.fields['payment']


class SignupForm(StyledForm, UserCreationForm):
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ['username', 'email']


class ProfileForm(StyledForm, forms.ModelForm):
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']
