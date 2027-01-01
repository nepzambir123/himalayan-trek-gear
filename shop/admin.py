from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.text import Truncator

from . import esewa, invoices, khalti, notices, payments
from .admin_display import PortalAdmin, ReadOnlyInline, SingleAdmin, badge, thumbnail
from .models import Category, Coupon, DeliveryArea, Offer, Order, OrderItem, Payment, Product, ProductImage, Review, ShopInfo
from .orders import cancel_order
from .templatetags.money import npr


@admin.register(Category)
class CategoryAdmin(PortalAdmin):
    list_display = ['name', 'number_of_products']
    search_fields = ['name']

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(size=Count('products'))

    @admin.display(description='Products', ordering='size')
    def number_of_products(self, category):
        return category.size


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


@admin.register(Product)
class ProductAdmin(PortalAdmin):
    inlines = [ProductImageInline]
    list_display = ['photo', 'name', 'category', 'price_npr', 'discount_percent', 'customer_pays', 'stock', 'featured', 'active']
    list_display_links = ['name']
    list_editable = ['price_npr', 'discount_percent', 'stock', 'featured', 'active']
    list_filter = ['category', 'active', 'featured']
    search_fields = ['name', 'description']
    actions = ['show_in_shop', 'hide_from_shop']
    fieldsets = [
        (None, {'fields': ['name', 'category', 'description', 'details']}),
        ('Price and stock', {'fields': ['price_npr', 'discount_percent', 'stock']}),
        ('Options', {'fields': ['sizes', 'colours']}),
        ('In the shop', {'fields': ['active', 'featured']}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).with_offers().prefetch_related('images')

    @admin.display(description='Photo')
    def photo(self, product):
        return thumbnail(product.cover and product.cover.image)

    @admin.display(description='Customer pays', ordering='sale_npr')
    def customer_pays(self, product):
        return npr(product.price_now)

    @admin.action(description='Show selected products in the shop', permissions=['change'])
    def show_in_shop(self, request, queryset):
        self.message_user(request, f'{queryset.update(active=True)} shown in the shop.', messages.SUCCESS)

    @admin.action(description='Hide selected products', permissions=['change'])
    def hide_from_shop(self, request, queryset):
        self.message_user(request, f'{queryset.update(active=False)} hidden.', messages.SUCCESS)


@admin.register(Offer)
class OfferAdmin(PortalAdmin):
    list_display = ['title', 'discount_percent', 'starts', 'ends', 'running', 'active']
    list_filter = ['active']
    search_fields = ['title']
    filter_horizontal = ['products']

    @admin.display(description='Now')
    def running(self, offer):
        return running_badge(offer)


@admin.register(Coupon)
class CouponAdmin(PortalAdmin):
    list_display = ['code', 'takes_off', 'min_order_npr', 'starts', 'ends', 'used', 'running', 'active']
    list_filter = ['active', 'kind']
    search_fields = ['code']

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(used_count=Count('orders', filter=~Q(orders__status=Order.Status.CANCELLED)))

    @admin.display(description='Takes off')
    def takes_off(self, coupon):
        return f'{coupon.value}%' if coupon.kind == Coupon.Kind.PERCENT else npr(coupon.value)

    @admin.display(description='Used', ordering='used_count')
    def used(self, coupon):
        return f'{coupon.used_count} of {coupon.max_uses}' if coupon.max_uses else coupon.used_count

    @admin.display(description='Now')
    def running(self, coupon):
        return running_badge(coupon)


def running_badge(thing):
    today = timezone.localdate()
    if not thing.active:
        return badge('none', 'Off')
    if thing.starts > today:
        return badge('new', 'Starts later')
    return badge('none', 'Ended') if thing.ends and thing.ends < today else badge('paid', 'Running')


@admin.register(ShopInfo)
class ShopInfoAdmin(SingleAdmin):
    fieldsets = [
        ('Contact details', {'fields': ['phone', 'email', 'address', 'hours', 'is_sample']}),
        ('WhatsApp and social media', {'fields': ['whatsapp', 'facebook', 'instagram', 'youtube', 'tiktok']}),
        ('Money', {'fields': ['usd_rate', 'advance_percent']}),
        ('Invoices', {'fields': ['pan_number', 'invoice_note']}),
        ('Stock', {'fields': ['low_stock']}),
    ]


@admin.register(DeliveryArea)
class DeliveryAreaAdmin(PortalAdmin):
    list_display = ['name', 'fee_npr', 'active']
    list_editable = ['fee_npr', 'active']


@admin.register(Review)
class ReviewAdmin(PortalAdmin):
    """Staff decide whether a review shows. They cannot change what the customer wrote."""
    list_display = ['name', 'about', 'rating', 'short', 'state', 'created_at']
    list_filter = ['status', 'rating']
    search_fields = ['name', 'text', 'product__name', 'trek__name']
    list_select_related = ['product', 'trek']
    date_hierarchy = 'created_at'
    fields = ['status', 'name', 'about', 'rating', 'text', 'user', 'created_at']
    readonly_fields = ['name', 'about', 'rating', 'text', 'user', 'created_at']
    actions = ['approve', 'reject']

    def has_add_permission(self, request):
        return False

    @admin.display(description='About')
    def about(self, review):
        return review.target

    @admin.display(description='Review')
    def short(self, review):
        return Truncator(review.text).chars(80)

    @admin.display(description='Status', ordering='status')
    def state(self, review):
        return badge({'pending': 'new', 'approved': 'paid', 'rejected': 'none'}[review.status], review.get_status_display())

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if 'status' in form.changed_data and obj.status != Review.Status.PENDING:
            notices.tell(f'review_{obj.status}', review=obj)

    def decide(self, request, queryset, status, word):
        done = 0
        for review in queryset.exclude(status=status):
            Review.objects.filter(pk=review.pk).update(status=status)
            notices.tell(f'review_{status}', review=review)
            self.log_change(request, review, f'{word}.')
            done += 1
        self.message_user(request, f'{done} {word.lower()}.', messages.SUCCESS if done else messages.WARNING)

    @admin.action(description='Approve: show on the website', permissions=['change'])
    def approve(self, request, queryset):
        self.decide(request, queryset, Review.Status.APPROVED, 'Approved')

    @admin.action(description='Do not publish', permissions=['change'])
    def reject(self, request, queryset):
        self.decide(request, queryset, Review.Status.REJECTED, 'Hidden')


class PaymentInline(ReadOnlyInline):
    model = Payment
    fields = ['kind', 'method', 'amount_npr', 'reference', 'status', 'created_at']


class InvoiceMixin:
    """Adds a printable invoice to orders and bookings."""
    def get_urls(self):
        name = f'{self.opts.app_label}_{self.opts.model_name}_invoice'
        return [path('<int:pk>/invoice/', self.admin_site.admin_view(self.invoice), name=name)] + super().get_urls()

    def invoice(self, request, pk):
        found = get_object_or_404(self.model, pk=pk)
        if not self.has_view_permission(request, found):
            raise PermissionDenied
        return TemplateResponse(request, 'portal/invoice.html', invoices.context(found))


class OrderItemInline(ReadOnlyInline):
    model = OrderItem
    show_change_link = False
    fields = ['product_name', 'size', 'colour', 'unit_price_npr', 'quantity']


@admin.register(Order)
class OrderAdmin(InvoiceMixin, PortalAdmin):
    inlines = [OrderItemInline, PaymentInline]
    list_display = ['id', 'name', 'progress', 'total', 'payment', 'payment_method', 'phone', 'delivery_area', 'created_at']
    list_display_links = ['id', 'name']
    list_filter = ['status', 'payment_method', 'payment_status', 'delivery_area']
    search_fields = ['=id', 'name', 'phone', 'user__email', 'transaction_id']
    date_hierarchy = 'created_at'
    actions = ['confirm', 'cash_received', 'check_online']
    fieldsets = [
        (None, {'fields': ['status', 'created_at']}),
        ('Deliver to', {'fields': ['name', 'phone', 'address', 'delivery_area', 'customer']}),
        ('Payment', {'fields': ['payment_method', 'payment_status', 'discount_npr', 'coupon', 'delivery_fee_npr', 'total', 'paid', 'remaining',
                                'pidx', 'transaction_id', 'esewa_uuid']}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user', 'coupon')

    def get_readonly_fields(self, request, obj=None):
        fixed = ['customer', 'delivery_area', 'delivery_fee_npr', 'discount_npr', 'coupon', 'total', 'paid', 'remaining', 'payment_method',
                 'payment_status', 'pidx', 'transaction_id', 'esewa_uuid', 'created_at']
        # Cancelling returns the stock, so it cannot be undone.
        return fixed + ['status'] if obj and obj.status == Order.Status.CANCELLED else fixed

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description='Total', ordering='total_npr')
    def total(self, order):
        return npr(order.total_npr)

    @admin.display(description='Received')
    def paid(self, order):
        return npr(order.paid_npr)

    @admin.display(description='Still to pay')
    def remaining(self, order):
        return npr(max(order.remaining_npr, 0))

    @admin.display(description='Payment', ordering='payment_status')
    def payment(self, order):
        return badge(order.payment_status, order.get_payment_status_display())

    @admin.display(description='Status', ordering='status')
    def progress(self, order):
        return badge(order.status, order.get_status_display())

    @admin.display(description='Customer account')
    def customer(self, order):
        user = order.user
        label = user.get_full_name() or user.email or user.username
        if user.is_staff:
            return label
        return format_html('<a href="{}">{}</a>', reverse('admin:portal_customer_change', args=[user.pk]), label)

    def save_model(self, request, obj, form, change):
        if 'status' in form.changed_data and obj.status == Order.Status.CANCELLED:
            cancel_order(obj)
            if obj.payment_status in (Order.Payment.PAID, Order.Payment.REVIEW) or obj.paid_npr > 0:
                messages.warning(request, 'This order has a payment. Send the money back, then record the refund here.')
        super().save_model(request, obj, form, change)
        if 'status' in form.changed_data and obj.status in (Order.Status.CONFIRMED, Order.Status.DELIVERED):
            notices.tell(f'order_{obj.status}', order=obj)

    @admin.action(description='Confirm selected orders', permissions=['change'])
    def confirm(self, request, queryset):
        done = 0
        for order in queryset.filter(status=Order.Status.NEW):
            Order.objects.filter(pk=order.pk).update(status=Order.Status.CONFIRMED)
            notices.tell('order_confirmed', order=order)
            self.log_change(request, order, 'Confirmed.')
            done += 1
        self.message_user(request, f'{done} confirmed.', messages.SUCCESS if done else messages.WARNING)

    @admin.action(description='Delivered and cash received (Cash on Delivery)', permissions=['receive'])
    def cash_received(self, request, queryset):
        done = 0
        for order in queryset:
            if payments.receive_cash(order, request.user):
                self.log_change(request, order, 'Delivered and cash received.')
                done += 1
        skipped = len(queryset) - done
        self.message_user(request, f'{done} delivered and paid.' + (f' {skipped} skipped: not Cash on Delivery, cancelled or already paid.' if skipped else ''),
                          messages.SUCCESS if done else messages.WARNING)

    def has_receive_permission(self, request):
        return request.user.has_perm('shop.change_order') and request.user.has_perm('shop.add_payment')

    @admin.action(description='Check payment with Khalti or eSewa', permissions=['change'])
    def check_online(self, request, queryset):
        for order in queryset.exclude(pidx=None, esewa_uuid=None):
            try:
                (khalti if order.pidx else esewa).check(order)
            except (khalti.KhaltiError, esewa.EsewaError):
                messages.error(request, f'{order}: could not reach {order.get_payment_method_display()}.')
            else:
                order.refresh_from_db()
                self.log_change(request, order, 'Checked the online payment.')
                messages.info(request, f'{order}: {order.get_payment_status_display()}.')


class PaymentForm(forms.ModelForm):
    def clean(self):
        data = super().clean()
        target, amount = data.get('order') or data.get('booking'), data.get('amount_npr')
        if data.get('order') and data.get('booking'):
            return data  # the model explains this one
        if target and amount and data.get('status') != Payment.Status.REJECTED:
            why = payments.problem(payments.lock(target), data.get('kind'), amount)
            if why:
                self.add_error('amount_npr', why)
        if data.get('method') != Payment.Method.CASH and not data.get('reference'):
            self.add_error('reference', 'Enter the transaction ID so this payment can be checked.')
        return data


@admin.register(Payment)
class PaymentAdmin(PortalAdmin):
    form = PaymentForm
    list_display = ['id', 'paid_for', 'kind', 'amount', 'method', 'reference', 'state', 'recorded_by', 'created_at']
    list_filter = ['status', 'kind', 'method']
    search_fields = ['reference', '=order__id', '=booking__id', 'order__name', 'booking__name']
    list_select_related = ['order', 'booking', 'recorded_by']
    date_hierarchy = 'created_at'
    autocomplete_fields = ['order', 'booking']
    actions = ['verify', 'reject']
    fields = ['order', 'booking', 'kind', 'method', 'amount_npr', 'reference', 'note', 'status']

    def get_fields(self, request, obj=None):
        return self.fields + (['recorded_by', 'verified_by', 'verified_at', 'created_at'] if obj else [])

    def get_readonly_fields(self, request, obj=None):
        return self.get_fields(request, obj) if obj else []

    def has_change_permission(self, request, obj=None):
        # A saved payment is a record. The actions verify or reject it; nobody rewrites it.
        return obj is None and super().has_change_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        if db_field.name == 'status':
            can = super().has_change_permission(request)  # someone who may only add leaves the check to a colleague
            kwargs['choices'] = [c for c in Payment.Status.choices if c[0] == 'pending' or (c[0] == 'verified' and can)]
        return super().formfield_for_choice_field(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        obj.recorded_by = request.user
        if obj.status == Payment.Status.VERIFIED:
            obj.verified_by, obj.verified_at = request.user, timezone.now()
        super().save_model(request, obj, form, change)
        payments.sync(payments.lock(obj.target))
        if obj.status == Payment.Status.VERIFIED:
            notices.money(obj)

    @admin.display(description='For')
    def paid_for(self, payment):
        return f'{payment.target}, {payment.target.name}'

    @admin.display(description='Amount', ordering='amount_npr')
    def amount(self, payment):
        return f"{'-' if payment.kind == Payment.Kind.REFUND else ''}{npr(payment.amount_npr)}"

    @admin.display(description='Status', ordering='status')
    def state(self, payment):
        return badge(payment.status, payment.get_status_display())

    @admin.action(description='Verify: the money has moved', permissions=['change'])
    def verify(self, request, queryset):
        for payment in queryset.filter(status=Payment.Status.PENDING):
            try:
                payments.verify(payment, request.user)
            except ValidationError as error:
                messages.error(request, f'{payment}: {error.message}')
            else:
                self.log_change(request, payment, 'Verified.')
                messages.success(request, f'{payment} verified.')

    @admin.action(description='Reject: the money never came', permissions=['change'])
    def reject(self, request, queryset):
        for payment in queryset.filter(status=Payment.Status.PENDING):
            payments.reject(payment)
            self.log_change(request, payment, 'Rejected.')
            messages.success(request, f'{payment} rejected.')
