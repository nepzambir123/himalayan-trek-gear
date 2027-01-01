import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from shop.models import HasPayments


class Pricing(models.TextChoices):
    PERSON = 'person', _('Per person')
    GROUP = 'group', _('Group package')


def total_for(pricing, price, people):
    """The only place a trek total is worked out."""
    return price if pricing == Pricing.GROUP else price * people


def group_field(label, default, **options):
    return models.PositiveSmallIntegerField(label, default=default, validators=[MinValueValidator(1), MaxValueValidator(50)], **options)


class Facility(models.Model):
    class Icon(models.TextChoices):
        GUIDE = 'guide', 'Guide'
        BED = 'bed', 'Bed'
        FOOD = 'food', 'Food'
        BUS = 'bus', 'Bus'
        SUPPORT = 'support', 'Support'
        PERMIT = 'permit', 'Permit'
        EMERGENCY = 'emergency', 'Emergency'
        OTHER = 'other', 'Tick'

    name = models.CharField(max_length=60, unique=True)
    description = models.CharField(max_length=160, blank=True)
    icon = models.CharField(max_length=10, choices=Icon, default=Icon.OTHER)
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first')

    class Meta:
        ordering = ['order', 'id']
        verbose_name_plural = 'facilities'

    def __str__(self):
        return self.name


class Destination(models.Model):
    """A trekking region. Its packages are the treks people book."""
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True, help_text='The end of the page address')
    summary = models.CharField('short description', max_length=200)
    description = models.TextField('detailed description', blank=True)
    best_season = models.CharField(max_length=100, blank=True, help_text='For example March to May, October to November')
    getting_there = models.TextField(blank=True)
    image = models.ImageField(upload_to='destinations/', blank=True)
    image_description = models.CharField(max_length=120, blank=True, help_text='Describe the photo for people who cannot see it')
    image_credit = models.CharField('photo credit', max_length=200, blank=True, help_text='Photographer and licence, if the photo is not yours')
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first')
    active = models.BooleanField(default=True, help_text='Untick to hide this destination from the website')

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name


class TrekPackage(models.Model):
    class Difficulty(models.TextChoices):
        EASY = 'easy', _('Easy')
        MODERATE = 'moderate', _('Moderate')
        HARD = 'hard', _('Challenging')

    name = models.CharField(max_length=80, unique=True)
    destination = models.ForeignKey(Destination, on_delete=models.SET_NULL, null=True, blank=True, related_name='packages')
    location = models.CharField(max_length=100, blank=True, help_text='Region and district, like Khumbu, Solukhumbu')
    summary = models.CharField('short description', max_length=200)
    description = models.TextField('detailed description', blank=True)
    image = models.ImageField(upload_to='treks/', blank=True)
    image_description = models.CharField(max_length=120, blank=True, help_text='Describe the photo for people who cannot see it')
    image_credit = models.CharField('photo credit', max_length=200, blank=True, help_text='Photographer and licence. Change this when you change the photo')
    image_source = models.URLField('photo source', max_length=500, blank=True, help_text='Page the photo came from')
    duration_days = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    price_npr = models.PositiveIntegerField('price per person (NPR)', validators=[MinValueValidator(1)])
    max_people = group_field('largest per-person booking', 20)
    group_price_npr = models.PositiveIntegerField('group price (NPR)', null=True, blank=True, validators=[MinValueValidator(1)],
                                                  help_text='One fixed price for the whole group. Leave empty to offer the per-person price only')
    group_size = group_field('recommended group size', 10)
    group_min = group_field('smallest group', 2)
    group_max = group_field('largest group', 12, help_text='The fixed price covers everyone up to this number')
    difficulty = models.CharField(max_length=10, choices=Difficulty)
    highest_point_m = models.PositiveSmallIntegerField('highest point (m)', null=True, blank=True)
    best_season = models.CharField(max_length=100, blank=True, help_text='For example March to May, October to November')
    weather_place = models.CharField(max_length=80, blank=True, help_text='Name of the place the forecast is for. Fill in all three to show the weather')
    latitude = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True, validators=[MinValueValidator(-90), MaxValueValidator(90)])
    longitude = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True, validators=[MinValueValidator(-180), MaxValueValidator(180)])
    featured = models.BooleanField(default=False, help_text='Show this package first on the home page')
    facilities = models.ManyToManyField(Facility, blank=True, related_name='packages', help_text='Ticked: included. Not ticked: shown to customers as not included')
    accommodation = models.TextField(blank=True)
    meals = models.TextField(blank=True)
    transportation = models.TextField(blank=True)
    guide_services = models.TextField(blank=True)
    included = models.TextField('also included', blank=True, help_text='Anything not in the facilities list. One item per line')
    excluded = models.TextField('also not included', blank=True, help_text='One item per line')
    safety = models.TextField('safety information')
    is_sample = models.BooleanField('sample details', default=False, help_text='Untick once the price, itinerary and safety details are checked')
    active = models.BooleanField(default=True, help_text='Untick to hide this package from the website')
    bookable = models.BooleanField('taking bookings', default=True, help_text='Untick to keep the page but stop new bookings')
    places_per_date = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1)],
                                                       help_text='Most trekkers who can start on one date. Leave empty for no limit')

    class Meta:
        ordering = ['id']
        constraints = [models.CheckConstraint(
            condition=models.Q(group_min__lte=models.F('group_size')) & models.Q(group_size__lte=models.F('group_max')), name='group_sizes_in_order',
            violation_error_message='The recommended group size must be between the smallest and the largest group.')]

    def __str__(self):
        return self.name

    def price_for(self, pricing):
        return self.group_price_npr if pricing == Pricing.GROUP else self.price_npr

    def limits(self, pricing):
        return (self.group_min, self.group_max) if pricing == Pricing.GROUP else (1, self.max_people)

    @property
    def has_weather(self):
        return bool(self.weather_place and self.latitude is not None and self.longitude is not None)

    def places_left(self, date, booking=None):
        """Places free on a start date, or None if there is no limit."""
        if self.places_per_date is None:
            return None
        others = self.bookings.filter(date=date).exclude(status=Booking.Status.CANCELLED).exclude(pk=booking.pk if booking else None)
        return max(self.places_per_date - (others.aggregate(n=models.Sum('people'))['n'] or 0), 0)

    def problems(self, pricing, people, date, booking=None):
        """Why this group cannot go on this date, by form field. Empty when it can."""
        found, (low, high) = {}, self.limits(pricing)
        if not low <= people <= high:
            what = _('The group package is for %(low)s to %(high)s people.') if pricing == Pricing.GROUP else _('Per-person bookings are for %(low)s to %(high)s people.')
            found['people'] = what % {'low': low, 'high': high}
        if not date:  # the price calculator works without one
            return found
        closed = self.closures.filter(starts__lte=date, ends__gte=date).first()
        left = self.places_left(date, booking)
        if closed:
            found['date'] = _('This trek is closed from %(first)s to %(last)s. Choose another date.') % {
                'first': f'{closed.starts:%d %b %Y}', 'last': f'{closed.ends:%d %b %Y}'}
        elif left is not None and people > left:
            found['date'] = _('Only %(left)s places are left on this date.') % {'left': left} if left else _('This date is full. Choose another date.')
        return found

    @property
    def included_list(self):
        return [x.strip() for x in self.included.splitlines() if x.strip()]

    @property
    def excluded_list(self):
        return [x.strip() for x in self.excluded.splitlines() if x.strip()]


class Closure(models.Model):
    package = models.ForeignKey(TrekPackage, on_delete=models.CASCADE, related_name='closures')
    starts = models.DateField('first day')
    ends = models.DateField('last day')
    reason = models.CharField(max_length=100, blank=True, help_text='Customers can see this, like Monsoon')

    class Meta:
        ordering = ['starts']
        verbose_name = 'closed dates'
        verbose_name_plural = 'closed dates'

    def __str__(self):
        return f'{self.starts} to {self.ends}'

    def clean(self):
        if self.starts and self.ends and self.ends < self.starts:
            raise ValidationError({'ends': 'This cannot be before the first day.'})


class TrekImage(models.Model):
    package = models.ForeignKey(TrekPackage, on_delete=models.CASCADE, related_name='gallery')
    image = models.ImageField(upload_to='treks/')
    description = models.CharField(max_length=120, help_text='Describe the photo for people who cannot see it')
    credit = models.CharField('photo credit', max_length=200, blank=True, help_text='Photographer and licence, if the photo is not yours')

    class Meta:
        ordering = ['id']
        verbose_name = 'extra photo'

    def __str__(self):
        return self.description


class Guide(models.Model):
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    licence_number = models.CharField(max_length=40, blank=True)
    languages = models.CharField(max_length=120, blank=True, help_text='Separate with commas: Nepali, English')
    notes = models.TextField(blank=True, help_text='Only staff see this')
    photo = models.ImageField(upload_to='guides/', blank=True)
    about = models.TextField('about this guide', blank=True, max_length=600, help_text='Customers can read this')
    on_website = models.BooleanField('show on the About Us page', default=False, help_text='Ask the guide first. Their phone and email are never shown')
    active = models.BooleanField(default=True, help_text='Untick if this guide no longer works with you')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def clash(self, first, last, booking):
        """Why this guide cannot lead the booking from first to last, or an empty string."""
        if not self.active:
            return f'{self} is not active.'
        leave = self.leave.filter(starts__lte=last, ends__gte=first).first()
        if leave:
            return f'{self} is away from {leave.starts:%d %b} to {leave.ends:%d %b %Y}.'
        others = (self.bookings.exclude(pk=booking.pk).exclude(status=Booking.Status.CANCELLED)
                  .filter(date__lte=last).select_related('package'))
        for other in others:
            same_group = other.package_id == booking.package_id and other.date == first
            if other.last_day >= first and not same_group:
                return f'{self} is leading {other} ({other.package_name}) from {other.date:%d %b} to {other.last_day:%d %b %Y}.'
        return ''


class GuideLeave(models.Model):
    guide = models.ForeignKey(Guide, on_delete=models.CASCADE, related_name='leave')
    starts = models.DateField()
    ends = models.DateField(help_text='Last day away')
    reason = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ['starts']
        verbose_name = 'time away'
        verbose_name_plural = 'time away'

    def __str__(self):
        return f'{self.starts} to {self.ends}'

    def clean(self):
        if self.starts and self.ends and self.ends < self.starts:
            raise ValidationError({'ends': 'This cannot be before the first day.'})


class TrekkingLocation(models.Model):
    """A place on one trek's map. Two treks that pass the same village each have their own."""
    package = models.ForeignKey(TrekPackage, on_delete=models.CASCADE, related_name='places', verbose_name='trek')
    name = models.CharField(max_length=80)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, validators=[MinValueValidator(-90), MaxValueValidator(90)], help_text='Like 27.804166')
    longitude = models.DecimalField(max_digits=9, decimal_places=6, validators=[MinValueValidator(-180), MaxValueValidator(180)], help_text='Like 86.709796')
    altitude_m = models.PositiveSmallIntegerField('altitude (m)', null=True, blank=True, validators=[MaxValueValidator(8849)])
    description = models.TextField(blank=True)
    accommodation = models.TextField('where trekkers sleep', blank=True)

    class Meta:
        ordering = ['package', 'id']
        verbose_name = 'place on the map'
        verbose_name_plural = 'places on the map'
        constraints = [models.UniqueConstraint(fields=['package', 'name'], name='one_place_per_name', violation_error_message='This trek already has a place with that name.')]

    def __str__(self):
        return self.name


class ItineraryImage(models.Model):
    location = models.ForeignKey(TrekkingLocation, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='itinerary/')
    description = models.CharField(max_length=160, help_text='Say what the photo shows. Visitors see this under it')
    credit = models.CharField('photo credit', max_length=200, blank=True, help_text='Photographer and licence, if the photo is not yours')
    source = models.URLField('photo source', max_length=500, blank=True, help_text='Page the photo came from')
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first')

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'photo'

    def __str__(self):
        return self.description


class ItineraryDay(models.Model):
    class Travel(models.TextChoices):
        WALK = 'walk', _('On foot')
        DRIVE = 'drive', _('By road')
        FLY = 'fly', _('By plane')
        DRIVE_WALK = 'drive_walk', _('By road, then on foot')
        FLY_WALK = 'fly_walk', _('By plane, then on foot')

    package = models.ForeignKey(TrekPackage, on_delete=models.CASCADE, related_name='days')
    day = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(60)])
    title = models.CharField(max_length=100)
    location = models.ForeignKey(TrekkingLocation, on_delete=models.SET_NULL, null=True, blank=True, related_name='days', verbose_name='place on the map',
                                 help_text='Where the numbered marker goes. Add the place first if it is not in the list')
    starts_from = models.ForeignKey(TrekkingLocation, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
                                    help_text="Needed on day 1. Later, leave empty to start from the day before's place")
    travel = models.CharField('how you travel', max_length=10, choices=Travel, default=Travel.WALK)
    distance_km = models.DecimalField('walking distance (km)', max_digits=4, decimal_places=1, null=True, blank=True, validators=[MinValueValidator(0)])
    walking_hours = models.CharField(max_length=20, blank=True, help_text='Like 5 to 6')
    activities = models.TextField()
    trail = models.JSONField(default=list, blank=True, editable=False)  # [[walk, drive or fly, [[latitude, longitude], ...]], ...]

    class Meta:
        ordering = ['day']
        constraints = [models.UniqueConstraint(fields=['package', 'day'], name='one_entry_per_day')]

    def __str__(self):
        return f'Day {self.day}: {self.title}'


class Booking(HasPayments, models.Model):
    class Status(models.TextChoices):
        NEW = 'new', _('Requested')
        CONFIRMED = 'confirmed', _('Confirmed')
        COMPLETED = 'completed', _('Completed')
        CANCELLED = 'cancelled', _('Cancelled')

    # The token is the private address of the booking page and stops double bookings.
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='bookings')
    package = models.ForeignKey(TrekPackage, on_delete=models.PROTECT, related_name='bookings')
    package_name = models.CharField(max_length=80)
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20)
    people = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(50)])
    date = models.DateField('preferred date')
    pricing = models.CharField(max_length=6, choices=Pricing, default=Pricing.PERSON)
    price_npr = models.PositiveIntegerField('price (NPR)')  # for one person, or for the whole group
    total_npr = models.PositiveIntegerField('total (NPR)')
    advance_npr = models.PositiveIntegerField('agreed advance (NPR)', default=0)
    guide = models.ForeignKey(Guide, on_delete=models.SET_NULL, null=True, blank=True, related_name='bookings')
    special_requests = models.TextField(blank=True, max_length=1000)
    staff_note = models.TextField(blank=True, help_text='Only staff see this')
    status = models.CharField(max_length=10, choices=Status, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'Booking {self.pk}'

    @property
    def is_group(self):
        return self.pricing == Pricing.GROUP

    @property
    def last_day(self):
        return self.date + timedelta(days=self.package.duration_days - 1)

    @property
    def payment_state(self):
        """A badge name and its label."""
        paid = self.paid_npr
        if self.status == self.Status.CANCELLED:
            return ('review', 'Refund due') if paid > 0 else ('none', 'Nothing due')
        if paid > self.total_npr:
            return 'review', 'Refund due'
        if paid == self.total_npr:
            return 'paid', 'Fully paid'
        if paid > 0:
            return ('confirmed', 'Advance paid') if paid >= self.advance_npr else ('new', 'Part of advance paid')
        return 'none', 'Not paid'
