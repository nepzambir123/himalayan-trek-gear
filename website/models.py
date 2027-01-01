"""Text and pictures staff can change: banners, About Us, FAQs, testimonials, blog and newsletter."""
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

safe_link = RegexValidator(r'^(/(?![/\\])|https://)\S*$', 'Start with / for a page on this site, or https:// for another site.')


class Banner(models.Model):
    class Place(models.TextChoices):
        HERO = 'hero', 'Big home page banner'
        NOTICE = 'notice', 'Notice at the top of every page'
        PROMO = 'promo', 'Promotion on the home page'

    place = models.CharField(max_length=10, choices=Place, default=Place.HERO)
    title = models.CharField(max_length=80)
    text = models.CharField(max_length=160, blank=True)
    image = models.ImageField(upload_to='banners/', blank=True, help_text='The big banner needs a wide photo, about 1920 x 1080')
    credit = models.CharField('photo credit', max_length=200, blank=True, help_text='Photographer and licence, if the photo is not yours')
    button = models.CharField('button text', max_length=30, blank=True)
    link = models.CharField(max_length=300, blank=True, validators=[safe_link], help_text='For example /shop/ or /treks/')
    starts = models.DateField(default=timezone.localdate)
    ends = models.DateField(null=True, blank=True, help_text='Last day. Leave empty for no end')
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first')
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', '-id']

    def __str__(self):
        return self.title

    def clean(self):
        errors = {}
        if self.place == self.Place.HERO and not self.image:
            errors['image'] = 'The big banner needs a photo.'
        if self.starts and self.ends and self.ends < self.starts:
            errors['ends'] = 'The banner cannot end before it starts.'
        if bool(self.button) != bool(self.link):
            errors['button' if self.link else 'link'] = 'Fill in both the button text and the link, or neither.'
        if errors:
            raise ValidationError(errors)

    @classmethod
    def live(cls, place):
        today = timezone.localdate()
        return cls.objects.filter(Q(ends=None) | Q(ends__gte=today), place=place, active=True, starts__lte=today)


class AboutPage(models.Model):
    title = models.CharField(max_length=100, default='About us')
    body = models.TextField()
    mission = models.TextField(blank=True)
    vision = models.TextField(blank=True)
    experience = models.TextField('our trekking experience', blank=True)
    achievements = models.TextField(blank=True, help_text='One per line. Only things you can prove. The section stays hidden while this is empty')
    image = models.ImageField(upload_to='about/', blank=True)
    image_description = models.CharField(max_length=120, blank=True, help_text='Describe the photo for people who cannot see it')

    class Meta:
        verbose_name = verbose_name_plural = 'About Us page'

    def __str__(self):
        return self.title

    @property
    def achievement_list(self):
        return [x.strip() for x in self.achievements.splitlines() if x.strip()]


class TeamMember(models.Model):
    name = models.CharField(max_length=80)
    role = models.CharField(max_length=80)
    about = models.TextField(blank=True, max_length=600)
    photo = models.ImageField(upload_to='team/', blank=True)
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first')
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name


class GalleryPhoto(models.Model):
    class Category(models.TextChoices):
        MOUNTAINS = 'mountains', _('Mountains')
        TRAILS = 'trails', _('Trails')
        CAMPING = 'camping', _('Camping')
        ADVENTURE = 'adventure', _('Adventure')
        GROUPS = 'groups', _('Trekking groups')
        EXPERIENCES = 'experiences', _('Trek life')

    image = models.ImageField(upload_to='gallery/')
    title = models.CharField(max_length=80)
    description = models.CharField(max_length=160, help_text='Describe the photo for people who cannot see it')
    category = models.CharField(max_length=12, choices=Category)
    credit = models.CharField('photo credit', max_length=200, blank=True, help_text='Photographer and licence, if the photo is not yours')
    source = models.URLField('photo source', max_length=500, blank=True, help_text='Page the photo came from')
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first')
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', '-id']
        verbose_name = 'gallery photo'

    def __str__(self):
        return self.title


class ContactMessage(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    subject = models.CharField(max_length=120)
    text = models.TextField('message', max_length=3000)
    answered = models.BooleanField(default=False)
    staff_note = models.TextField(blank=True, help_text='Only staff see this')
    created_at = models.DateTimeField('received', auto_now_add=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'{self.name}: {self.subject}'


class Faq(models.Model):
    question = models.CharField(max_length=200)
    answer = models.TextField()
    order = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first')
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'FAQ'

    def __str__(self):
        return self.question


class Testimonial(models.Model):
    name = models.CharField(max_length=80)
    place = models.CharField('where they are from', max_length=80, blank=True)
    text = models.TextField(max_length=600, help_text='Only use words a real customer gave you permission to publish')
    rating = models.PositiveSmallIntegerField(default=5, validators=[MinValueValidator(1), MaxValueValidator(5)], help_text='1 to 5')
    active = models.BooleanField(default=False, help_text='Tick to show it on the home page')

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return self.name


class Post(models.Model):
    class Category(models.TextChoices):
        TREKS = 'treks', _('Trekking guides')
        NEPAL = 'nepal', _('Nepal travel')
        PREPARE = 'prepare', _('Preparation tips')
        PLACES = 'places', _('Mountain destinations')
        GEAR = 'gear', _('Equipment guides')
        STORIES = 'stories', _('Adventure stories')

    title = models.CharField(max_length=120)
    category = models.CharField(max_length=10, choices=Category, default=Category.TREKS)
    slug = models.SlugField(max_length=120, unique=True, help_text='The end of the page address')
    summary = models.CharField(max_length=200)
    body = models.TextField()
    image = models.ImageField(upload_to='blog/', blank=True)
    image_description = models.CharField(max_length=120, blank=True, help_text='Describe the photo for people who cannot see it')
    credit = models.CharField('photo credit', max_length=200, blank=True, help_text='Photographer and licence, if the photo is not yours')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, editable=False, related_name='+')
    published = models.BooleanField(default=False)
    publish_on = models.DateField(default=timezone.localdate, help_text='A later date keeps the post hidden until then')

    class Meta:
        ordering = ['-publish_on', '-id']
        verbose_name = 'blog post'

    def __str__(self):
        return self.title

    @classmethod
    def live(cls):
        return cls.objects.filter(published=True, publish_on__lte=timezone.localdate())


class Subscriber(models.Model):
    email = models.EmailField(unique=True)
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)  # the private unsubscribe address
    active = models.BooleanField('subscribed', default=True)
    created_at = models.DateTimeField('joined', auto_now_add=True)

    class Meta:
        ordering = ['-id']
        verbose_name = 'newsletter subscriber'

    def __str__(self):
        return self.email
