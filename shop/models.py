import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ['id']
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='products')
    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=200)
    details = models.TextField(blank=True)
    sizes = models.CharField(max_length=120, blank=True, help_text='Separate with commas: S, M, L')
    colours = models.CharField(max_length=120, blank=True, help_text='Separate with commas: Green, Black')
    price_npr = models.PositiveIntegerField('price (NPR)', validators=[MinValueValidator(1)])
    stock = models.PositiveIntegerField(default=0)
    featured = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name

    @property
    def cover(self):
        return next(iter(self.images.all()), None)

    @property
    def size_list(self):
        return [s.strip() for s in self.sizes.split(',') if s.strip()]

    @property
    def colour_list(self):
        return [c.strip() for c in self.colours.split(',') if c.strip()]


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='products/')
    description = models.CharField(max_length=120, help_text='Describe the photo for people who cannot see it')
    credit = models.CharField('photo credit', max_length=200, blank=True, help_text='Photographer and licence, if the photo is not yours')
    source = models.URLField('photo source', max_length=500, blank=True, help_text='Page the photo came from')
    is_sample = models.BooleanField('example photo', default=False, help_text='Tick if this is not a photo of the item you sell')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.description


class DeliveryArea(models.Model):
    name = models.CharField(max_length=60, unique=True)
    fee_npr = models.PositiveIntegerField('fee (NPR)')
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'Received'
        CONFIRMED = 'confirmed', 'Confirmed'
        DELIVERED = 'delivered', 'Delivered'
        CANCELLED = 'cancelled', 'Cancelled'

    class Method(models.TextChoices):
        COD = 'cod', 'Cash on Delivery'
        KHALTI = 'khalti', 'Khalti (test)'

    class Payment(models.TextChoices):
        UNPAID = 'unpaid', 'Not paid'
        PAID = 'paid', 'Paid'
        REVIEW = 'review', 'Needs checking'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)  # stops double orders
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    address = models.CharField(max_length=250)
    delivery_area = models.CharField(max_length=60)
    delivery_fee_npr = models.PositiveIntegerField()
    total_npr = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status, default=Status.NEW)
    payment_method = models.CharField(max_length=10, choices=Method, default=Method.COD)
    payment_status = models.CharField(max_length=10, choices=Payment, default=Payment.UNPAID)
    pidx = models.CharField('Khalti payment ID', max_length=64, unique=True, null=True, blank=True)
    payment_url = models.URLField(max_length=500, blank=True)
    transaction_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

    @property
    def can_pay(self):
        return (self.payment_method == self.Method.KHALTI and self.payment_status == self.Payment.UNPAID
                and self.status != self.Status.CANCELLED)

    def __str__(self):
        return f'Order {self.pk}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    product_name = models.CharField(max_length=100)
    size = models.CharField(max_length=120, blank=True)
    colour = models.CharField(max_length=120, blank=True)
    unit_price_npr = models.PositiveIntegerField()
    quantity = models.PositiveIntegerField()

    @property
    def line_total(self):
        return self.unit_price_npr * self.quantity

    def __str__(self):
        return f'{self.product_name} x {self.quantity}'


class ShopInfo(models.Model):
    """The one set of contact details shown at the bottom of every page."""
    phone = models.CharField(max_length=30)
    email = models.EmailField()
    address = models.CharField(max_length=150)
    hours = models.CharField('opening hours', max_length=100)
    is_sample = models.BooleanField('sample details', default=False, help_text='Untick once these are your real details')

    class Meta:
        verbose_name = verbose_name_plural = 'contact details'

    def __str__(self):
        return 'Contact details'
