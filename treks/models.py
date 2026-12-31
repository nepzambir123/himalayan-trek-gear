import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class TrekPackage(models.Model):
    class Difficulty(models.TextChoices):
        EASY = 'easy', 'Easy'
        MODERATE = 'moderate', 'Moderate'
        HARD = 'hard', 'Challenging'

    name = models.CharField(max_length=80, unique=True)
    summary = models.CharField('short description', max_length=200)
    image = models.ImageField(upload_to='treks/', blank=True)
    image_description = models.CharField(max_length=120, blank=True, help_text='Describe the photo for people who cannot see it')
    image_credit = models.CharField('photo credit', max_length=200, blank=True, help_text='Photographer and licence. Change this when you change the photo')
    image_source = models.URLField('photo source', max_length=500, blank=True, help_text='Page the photo came from')
    duration_days = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    price_npr = models.PositiveIntegerField('price per person (NPR)', validators=[MinValueValidator(1)])
    difficulty = models.CharField(max_length=10, choices=Difficulty)
    accommodation = models.TextField()
    meals = models.TextField()
    transportation = models.TextField()
    guide_services = models.TextField()
    included = models.TextField(help_text='One item per line')
    excluded = models.TextField(help_text='One item per line')
    safety = models.TextField('safety information')
    is_sample = models.BooleanField('sample details', default=False, help_text='Untick once the price, itinerary and safety details are checked')
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.name

    @property
    def included_list(self):
        return [x.strip() for x in self.included.splitlines() if x.strip()]

    @property
    def excluded_list(self):
        return [x.strip() for x in self.excluded.splitlines() if x.strip()]


class ItineraryDay(models.Model):
    package = models.ForeignKey(TrekPackage, on_delete=models.CASCADE, related_name='days')
    day = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    title = models.CharField(max_length=100)
    activities = models.TextField()

    class Meta:
        ordering = ['day']
        constraints = [models.UniqueConstraint(fields=['package', 'day'], name='one_entry_per_day')]

    def __str__(self):
        return f'Day {self.day}: {self.title}'


class Booking(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'Requested'
        CONFIRMED = 'confirmed', 'Confirmed'
        CANCELLED = 'cancelled', 'Cancelled'

    # The token is the private address of the booking page and stops double bookings.
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='bookings')
    package = models.ForeignKey(TrekPackage, on_delete=models.PROTECT, related_name='bookings')
    package_name = models.CharField(max_length=80)
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20)
    people = models.PositiveSmallIntegerField()
    date = models.DateField('preferred date')
    price_npr = models.PositiveIntegerField('price per person (NPR)')
    total_npr = models.PositiveIntegerField('total (NPR)')
    status = models.CharField(max_length=10, choices=Status, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'Booking {self.pk}'
