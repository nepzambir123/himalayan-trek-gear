from django.contrib import admin, messages

from . import khalti
from .models import Category, DeliveryArea, Order, OrderItem, Product, ProductImage, ShopInfo
from .orders import cancel_order

admin.site.site_header = 'Himalayan Trek Gear'
admin.site.register(Category)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    inlines = [ProductImageInline]
    list_display = ['name', 'category', 'price_npr', 'stock', 'featured', 'active']
    list_editable = ['price_npr', 'stock', 'featured', 'active']
    list_filter = ['category', 'active']
    search_fields = ['name']


@admin.register(ShopInfo)
class ShopInfoAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not ShopInfo.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeliveryArea)
class DeliveryAreaAdmin(admin.ModelAdmin):
    list_display = ['name', 'fee_npr', 'active']
    list_editable = ['fee_npr', 'active']


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    fields = readonly_fields = ['product_name', 'size', 'colour', 'unit_price_npr', 'quantity']
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    inlines = [OrderItemInline]
    list_display = ['id', 'name', 'phone', 'delivery_area', 'total_npr', 'payment_method', 'payment_status', 'status', 'created_at']
    list_filter = ['status', 'payment_method', 'payment_status', 'delivery_area']
    search_fields = ['name', 'phone']
    exclude = ['payment_url']
    actions = ['check_khalti']

    def get_readonly_fields(self, request, obj=None):
        fixed = ['user', 'delivery_area', 'delivery_fee_npr', 'total_npr', 'payment_method', 'payment_status', 'pidx', 'transaction_id', 'created_at']
        # Cancelling returns the stock, so it cannot be undone.
        return fixed + ['status'] if obj and obj.status == Order.Status.CANCELLED else fixed

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if 'status' in form.changed_data and obj.status == Order.Status.CANCELLED:
            cancel_order(obj)
            if obj.payment_status != Order.Payment.UNPAID:
                messages.warning(request, 'This order has a Khalti payment. Refund it in Khalti.')
        super().save_model(request, obj, form, change)

    @admin.action(description='Check payment with Khalti', permissions=['change'])
    def check_khalti(self, request, queryset):
        for order in queryset.exclude(pidx=None):
            try:
                khalti.check(order)
            except khalti.KhaltiError:
                messages.error(request, f'{order}: could not reach Khalti.')
            else:
                order.refresh_from_db()
                messages.info(request, f'{order}: {order.get_payment_status_display()}.')
