import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Max, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .offers import ProductQuerySet

USD_RATE = Decimal('149.59')  # Nepal Rastra Bank, 31 Dec 2026. Change it in Admin, not here.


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
    discount_percent = models.PositiveSmallIntegerField('discount (%)', default=0, validators=[MaxValueValidator(90)],
                                                        help_text='0 for no discount. Customers see the old price crossed out')
    stock = models.PositiveIntegerField(default=0)
    featured = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name

    @property
    def percent_off(self):
        offer = self.__dict__.get('offer_percent')  # already loaded by with_offers()
        if offer is None:
            offer = Offer.live().filter(products=self).aggregate(best=Max('discount_percent'))['best'] or 0
        return max(self.discount_percent, offer)

    @property
    def price_now(self):
        """What the customer pays. Always use this, not price_npr, to charge someone."""
        return max(1, self.price_npr * (100 - self.percent_off) // 100)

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


class Offer(models.Model):
    """A discount on chosen products between two dates."""
    title = models.CharField(max_length=80)
    text = models.CharField(max_length=200, blank=True, help_text='Shown on the home page while the offer runs')
    discount_percent = models.PositiveSmallIntegerField('discount (%)', validators=[MinValueValidator(1), MaxValueValidator(90)])
    products = models.ManyToManyField(Product, related_name='offers')
    starts = models.DateField(default=timezone.localdate)
    ends = models.DateField(help_text='Last day of the offer')
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-ends', '-id']
        verbose_name = 'special offer'

    def __str__(self):
        return self.title

    def clean(self):
        if self.starts and self.ends and self.ends < self.starts:
            raise ValidationError({'ends': 'The offer cannot end before it starts.'})

    @classmethod
    def live(cls):
        today = timezone.localdate()
        return cls.objects.filter(active=True, starts__lte=today, ends__gte=today)


class Coupon(models.Model):
    class Kind(models.TextChoices):
        PERCENT = 'percent', 'Percent off'
        AMOUNT = 'amount', 'Rupees off'

    code = models.CharField(max_length=20, unique=True, validators=[RegexValidator(r'^[A-Z0-9-]{3,}$', 'Use at least 3 capital letters, numbers or dashes.')])
    kind = models.CharField(max_length=10, choices=Kind, default=Kind.PERCENT)
    value = models.PositiveIntegerField(validators=[MinValueValidator(1)], help_text='10 means 10% or NPR 10, depending on the kind')
    min_order_npr = models.PositiveIntegerField('smallest order (NPR)', default=0, help_text='Before delivery')
    starts = models.DateField(default=timezone.localdate)
    ends = models.DateField(null=True, blank=True, help_text='Last day. Leave empty for no end')
    max_uses = models.PositiveIntegerField('how many orders can use it', null=True, blank=True, help_text='Leave empty for no limit')
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return self.code

    def clean(self):
        if self.kind == self.Kind.PERCENT and self.value and self.value > 90:
            raise ValidationError({'value': 'A percent coupon can take off 90% at most.'})
        if self.starts and self.ends and self.ends < self.starts:
            raise ValidationError({'ends': 'The coupon cannot end before it starts.'})

    @property
    def uses(self):
        return self.orders.exclude(status=Order.Status.CANCELLED).count()

    def problem(self, subtotal):
        """Why this coupon cannot be used now, or an empty string."""
        today = timezone.localdate()
        if not self.active or today < self.starts or (self.ends and today > self.ends):
            return 'This coupon is not valid today.'
        if subtotal < self.min_order_npr:
            return f'This coupon needs an order of at least NPR {self.min_order_npr:,}.'
        if self.max_uses is not None and self.uses >= self.max_uses:
            return 'This coupon has been used up.'
        return ''

    def discount_for(self, subtotal):
        off = subtotal * self.value // 100 if self.kind == self.Kind.PERCENT else self.value
        return min(off, subtotal)


class DeliveryArea(models.Model):
    name = models.CharField(max_length=60, unique=True)
    fee_npr = models.PositiveIntegerField('fee (NPR)')
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name


class HasPayments:
    """Shared by orders and trek bookings. Only verified money counts."""
    @property
    def paid_npr(self):
        return sum(p.signed_npr for p in self.payments.all() if p.status == Payment.Status.VERIFIED)

    @property
    def remaining_npr(self):
        return self.total_npr - self.paid_npr


class Order(HasPayments, models.Model):
    class Status(models.TextChoices):
        NEW = 'new', _('Received')
        CONFIRMED = 'confirmed', _('Confirmed')
        DELIVERED = 'delivered', _('Delivered')
        CANCELLED = 'cancelled', _('Cancelled')

    class Method(models.TextChoices):
        COD = 'cod', _('Cash on Delivery')
        KHALTI = 'khalti', 'Khalti (test)'
        ESEWA = 'esewa', 'eSewa (test)'

    class Payment(models.TextChoices):
        UNPAID = 'unpaid', _('Not paid')
        PAID = 'paid', _('Paid')
        REVIEW = 'review', _('Needs checking')
        REFUNDED = 'refunded', _('Refunded')

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)  # stops double orders
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    address = models.CharField(max_length=250)
    delivery_area = models.CharField(max_length=60)
    delivery_fee_npr = models.PositiveIntegerField()
    coupon = models.ForeignKey(Coupon, on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    discount_npr = models.PositiveIntegerField('coupon discount (NPR)', default=0)
    total_npr = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status, default=Status.NEW)
    payment_method = models.CharField(max_length=10, choices=Method, default=Method.COD)
    payment_status = models.CharField(max_length=10, choices=Payment, default=Payment.UNPAID)
    pidx = models.CharField('Khalti payment ID', max_length=64, unique=True, null=True, blank=True)
    payment_url = models.URLField(max_length=500, blank=True)
    esewa_uuid = models.CharField('eSewa payment ID', max_length=64, unique=True, null=True, blank=True)
    transaction_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

    @property
    def can_pay(self):
        return (self.payment_method != self.Method.COD and self.payment_status == self.Payment.UNPAID
                and self.status != self.Status.CANCELLED and not self.paid_npr)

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


class Payment(models.Model):
    """Every rupee received or refunded, for an order or a trek booking. Rows are never edited or deleted."""
    class Kind(models.TextChoices):
        PAYMENT = 'payment', 'Payment'
        REFUND = 'refund', 'Refund'

    class Method(models.TextChoices):
        CASH = 'cash', 'Cash'
        KHALTI = 'khalti', 'Khalti'
        ESEWA = 'esewa', 'eSewa'
        BANK = 'bank', 'Bank transfer'

    class Status(models.TextChoices):
        PENDING = 'pending', 'To verify'
        VERIFIED = 'verified', 'Verified'
        REJECTED = 'rejected', 'Rejected'

    order = models.ForeignKey(Order, on_delete=models.PROTECT, null=True, blank=True, related_name='payments')
    booking = models.ForeignKey('treks.Booking', on_delete=models.PROTECT, null=True, blank=True, related_name='payments')
    kind = models.CharField(max_length=10, choices=Kind, default=Kind.PAYMENT)
    method = models.CharField(max_length=10, choices=Method, default=Method.CASH)
    amount_npr = models.PositiveIntegerField('amount (NPR)', validators=[MinValueValidator(1)])
    reference = models.CharField(max_length=64, blank=True, help_text='Transaction ID or receipt number. Needed unless it was cash')
    note = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']
        constraints = [
            models.CheckConstraint(condition=Q(order=None, booking__isnull=False) | Q(order__isnull=False, booking=None),
                                   name='payment_for_one_thing', violation_error_message='Choose an order or a booking, not both.'),
            models.UniqueConstraint(fields=['method', 'kind', 'reference'], condition=~Q(reference='') & ~Q(status='rejected'),
                                    name='payment_reference_once', violation_error_message='This transaction is already recorded.'),
        ]

    def __str__(self):
        return f'{self.get_kind_display()} {self.pk}'

    @property
    def target(self):
        return self.order or self.booking

    @property
    def signed_npr(self):
        return -self.amount_npr if self.kind == self.Kind.REFUND else self.amount_npr


class Review(models.Model):
    """One customer's opinion of something they really bought or a trek they finished. Staff approve it before it shows."""
    class Status(models.TextChoices):
        PENDING = 'pending', _('Waiting for approval')
        APPROVED = 'approved', _('Approved')
        REJECTED = 'rejected', _('Not published')

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, null=True, blank=True, related_name='reviews')
    trek = models.ForeignKey('treks.TrekPackage', on_delete=models.CASCADE, null=True, blank=True, related_name='reviews')
    name = models.CharField('name to show', max_length=60)
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    text = models.TextField('review', max_length=1000)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    created_at = models.DateTimeField('written', auto_now_add=True)

    class Meta:
        ordering = ['-id']
        constraints = [
            models.CheckConstraint(condition=Q(product=None, trek__isnull=False) | Q(product__isnull=False, trek=None), name='review_for_one_thing'),
            models.UniqueConstraint(fields=['user', 'product'], name='one_review_per_product'),
            models.UniqueConstraint(fields=['user', 'trek'], name='one_review_per_trek'),
        ]

    def __str__(self):
        return f'{self.name}, {self.rating}/5'

    @property
    def target(self):
        return self.product or self.trek

    @staticmethod
    def allowed(user, thing):
        """Only after the order was delivered or the trek was completed."""
        if not user.is_authenticated:
            return False
        if isinstance(thing, Product):
            return OrderItem.objects.filter(product=thing, order__user=user, order__status=Order.Status.DELIVERED).exists()
        return thing.bookings.filter(user=user, status='completed').exists()


class WishlistItem(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='wishlist')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, null=True, blank=True, related_name='wished_by')
    trek = models.ForeignKey('treks.TrekPackage', on_delete=models.CASCADE, null=True, blank=True, related_name='wished_by')
    destination = models.ForeignKey('treks.Destination', on_delete=models.CASCADE, null=True, blank=True, related_name='wished_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']
        constraints = [
            models.CheckConstraint(condition=Q(product__isnull=False, trek=None, destination=None) | Q(product=None, trek__isnull=False, destination=None)
                                   | Q(product=None, trek=None, destination__isnull=False), name='wish_for_one_thing'),
            models.UniqueConstraint(fields=['user', 'product'], name='wish_once'),
            models.UniqueConstraint(fields=['user', 'trek'], name='wish_trek_once'),
            models.UniqueConstraint(fields=['user', 'destination'], name='wish_destination_once'),
        ]

    def __str__(self):
        return str(self.product or self.trek or self.destination)


PHONE = RegexValidator(r'^\+?\d[\d -]{6,18}$', _('Enter a valid phone number.'))


class CustomerDetails(models.Model):
    """Contact details a customer saves once, to fill in checkout and booking forms."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='details')
    phone = models.CharField(max_length=20, blank=True, validators=[PHONE])
    address = models.CharField(max_length=250, blank=True)
    city = models.CharField(max_length=60, blank=True)
    country = models.CharField(max_length=60, blank=True)
    birth_date = models.DateField('date of birth', null=True, blank=True)
    emergency_name = models.CharField('emergency contact', max_length=100, blank=True)
    emergency_phone = models.CharField('emergency contact phone', max_length=20, blank=True, validators=[PHONE])

    class Meta:
        verbose_name = verbose_name_plural = 'customer details'

    def __str__(self):
        return f'Details of {self.user}'


class ProfilePhoto(models.Model):
    """A small copy of the customer's photo. It is kept here, not with the public shop photos, so only they can open it."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='photo')
    data = models.BinaryField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Photo of {self.user}'


class Notification(models.Model):
    """News about the customer's own orders, treks, payments and reviews. shop/notices.py writes them."""
    class Kind(models.TextChoices):
        ORDER_CONFIRMED = 'order_confirmed', _('Your order is confirmed')
        ORDER_DELIVERED = 'order_delivered', _('Your order is delivered')
        ORDER_CANCELLED = 'order_cancelled', _('Your order is cancelled')
        BOOKING_CONFIRMED = 'booking_confirmed', _('Your trek is confirmed')
        BOOKING_CHANGED = 'booking_changed', _('Your trek booking has changed')
        BOOKING_COMPLETED = 'booking_completed', _('Your trek is completed')
        BOOKING_CANCELLED = 'booking_cancelled', _('Your trek booking is cancelled')
        PAYMENT_RECEIVED = 'payment_received', _('We received your payment')
        PAYMENT_REJECTED = 'payment_rejected', _('We could not find your payment')
        PAYMENT_REFUNDED = 'payment_refunded', _('We sent you a refund')
        REVIEW_APPROVED = 'review_approved', _('Your review is published')
        REVIEW_REJECTED = 'review_rejected', _('Your review was not published')

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    kind = models.CharField(max_length=20, choices=Kind)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    booking = models.ForeignKey('treks.Booking', on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    review = models.ForeignKey(Review, on_delete=models.CASCADE, null=True, blank=True, related_name='+')
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return self.get_kind_display()

    @property
    def topic(self):
        """Which icon to show: order, booking, payment or review."""
        return self.kind.split('_')[0]


class ShopInfo(models.Model):
    """The one set of contact details shown at the bottom of every page."""
    phone = models.CharField(max_length=30)
    email = models.EmailField()
    address = models.CharField(max_length=150)
    hours = models.CharField('opening hours', max_length=100)
    whatsapp = models.CharField('WhatsApp number', max_length=20, blank=True, validators=[RegexValidator(r'^\+?\d[\d ]{7,17}$', 'Enter the number with its country code.')],
                                help_text='With the country code, like +977 9800000000. Leave empty to hide the button')
    facebook = models.URLField(blank=True, help_text='Empty links are not shown')
    instagram = models.URLField(blank=True)
    youtube = models.URLField('YouTube', blank=True)
    tiktok = models.URLField('TikTok', blank=True)
    usd_rate = models.DecimalField('rupees for one US dollar', max_digits=7, decimal_places=2, default=USD_RATE,
                                   validators=[MinValueValidator(1)], help_text='Used to show prices in dollars. See nrb.org.np for the daily rate')
    pan_number = models.CharField('PAN or VAT number', max_length=20, blank=True, help_text='Printed on invoices')
    invoice_note = models.CharField(max_length=200, blank=True, help_text='Printed at the bottom of invoices')
    advance_percent = models.PositiveSmallIntegerField('trek advance (%)', default=30, validators=[MaxValueValidator(100)],
                                                       help_text='Advance asked for on new trek bookings')
    low_stock = models.PositiveSmallIntegerField('low stock level', default=5, help_text='The dashboard warns at this number or fewer')
    is_sample = models.BooleanField('sample details', default=False, help_text='Untick once these are your real details')

    class Meta:
        verbose_name = verbose_name_plural = 'business settings'

    def __str__(self):
        return 'Business settings'
