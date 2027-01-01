from django.contrib import admin
from django.utils import timezone

from portal.exports import EXCEL, attachment, sheet
from shop.admin_display import PortalAdmin, SingleAdmin, badge, thumbnail

from .models import AboutPage, Banner, ContactMessage, Faq, GalleryPhoto, Post, Subscriber, TeamMember, Testimonial


@admin.register(Banner)
class BannerAdmin(PortalAdmin):
    list_display = ['photo', 'title', 'place', 'starts', 'ends', 'order', 'active']
    list_display_links = ['title']
    list_editable = ['order', 'active']
    list_filter = ['place', 'active']
    search_fields = ['title', 'text']

    @admin.display(description='Photo')
    def photo(self, banner):
        return thumbnail(banner.image)


@admin.register(AboutPage)
class AboutPageAdmin(SingleAdmin):
    pass


@admin.register(TeamMember)
class TeamMemberAdmin(PortalAdmin):
    list_display = ['photo_small', 'name', 'role', 'order', 'active']
    list_display_links = ['name']
    list_editable = ['order', 'active']
    search_fields = ['name', 'role']

    @admin.display(description='Photo')
    def photo_small(self, member):
        return thumbnail(member.photo)


@admin.register(GalleryPhoto)
class GalleryPhotoAdmin(PortalAdmin):
    list_display = ['photo', 'title', 'category', 'order', 'active']
    list_display_links = ['title']
    list_editable = ['category', 'order', 'active']
    list_filter = ['category', 'active']
    search_fields = ['title', 'description', 'credit']

    @admin.display(description='Photo')
    def photo(self, picture):
        return thumbnail(picture.image)


@admin.register(ContactMessage)
class ContactMessageAdmin(PortalAdmin):
    list_display = ['name', 'subject', 'email', 'phone', 'answered', 'created_at']
    list_editable = ['answered']
    list_filter = ['answered']
    search_fields = ['name', 'email', 'phone', 'subject', 'text']
    date_hierarchy = 'created_at'
    fields = ['answered', 'name', 'email', 'phone', 'subject', 'text', 'created_at', 'staff_note']
    readonly_fields = ['name', 'email', 'phone', 'subject', 'text', 'created_at']

    def has_add_permission(self, request):
        return False


@admin.register(Faq)
class FaqAdmin(PortalAdmin):
    list_display = ['question', 'order', 'active']
    list_editable = ['order', 'active']
    list_filter = ['active']
    search_fields = ['question', 'answer']


@admin.register(Testimonial)
class TestimonialAdmin(PortalAdmin):
    list_display = ['name', 'place', 'rating', 'active']
    list_editable = ['active']
    list_filter = ['active', 'rating']
    search_fields = ['name', 'text']


@admin.register(Post)
class PostAdmin(PortalAdmin):
    list_display = ['title', 'category', 'state', 'publish_on', 'author']
    list_filter = ['published', 'category']
    search_fields = ['title', 'summary', 'body']
    prepopulated_fields = {'slug': ['title']}
    date_hierarchy = 'publish_on'

    @admin.display(description='Status')
    def state(self, post):
        if not post.published:
            return badge('none', 'Draft')
        return badge('new', 'Scheduled') if post.publish_on > timezone.localdate() else badge('paid', 'Published')

    def save_model(self, request, obj, form, change):
        obj.author = obj.author or request.user
        super().save_model(request, obj, form, change)


@admin.register(Subscriber)
class SubscriberAdmin(PortalAdmin):
    list_display = ['email', 'active', 'created_at']
    list_filter = ['active']
    search_fields = ['email']
    readonly_fields = ['created_at']
    actions = ['export']

    @admin.action(description='Export selected to Excel', permissions=['view'])
    def export(self, request, queryset):
        rows = [[s.email, 'Yes' if s.active else 'No', f'{timezone.localtime(s.created_at):%Y-%m-%d}',
                 request.build_absolute_uri(f'/newsletter/stop/{s.token}/')] for s in queryset]
        return attachment(sheet('Subscribers', ['Email', 'Subscribed', 'Joined', 'Unsubscribe link'], rows), EXCEL, 'subscribers.xlsx')
