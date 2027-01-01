from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path

from shop import accounts, views
from treks import views as treks

from .sitemaps import SITEMAPS

urlpatterns = [
    path('', views.home, name='home'),
    path('shop/', views.shop, name='shop'),
    path('product/<int:pk>/', views.product, name='product'),
    path('product/<int:pk>/review/', views.write_review, {'kind': 'product'}, name='product_review'),
    path('search/', views.search, name='search'),
    path('wishlist/', views.wishlist, name='wishlist'),
    path('wishlist/<int:pk>/', views.wish, name='wish'),
    path('currency/', views.set_currency, name='set_currency'),
    path('i18n/', include('django.conf.urls.i18n')),
    path('sitemap.xml', sitemap, {'sitemaps': SITEMAPS}, name='sitemap'),
    path('cart/', views.cart, name='cart'),
    path('cart/add/<int:pk>/', views.cart_add, name='cart_add'),
    path('cart/coupon/', views.coupon, name='coupon'),
    path('cart/update/', views.cart_update, name='cart_update'),
    path('checkout/', views.checkout, name='checkout'),
    path('account/', views.account, name='account'),
    path('account/signup/', accounts.sign_up, name='signup'),
    path('account/login/', accounts.log_in, name='login'),
    path('account/confirm/', accounts.confirm, name='confirm'),
    path('account/password/change/', accounts.change_password, name='change_password'),
    path('account/password/', accounts.forgot_password, name='forgot_password'),
    path('account/password/new/', accounts.new_password, name='new_password'),
    path('account/logout/', auth.LogoutView.as_view(), name='logout'),
    path('orders/<int:pk>/', views.order, name='order'),
    path('orders/<int:pk>/invoice/', views.order_invoice, name='order_invoice'),
    path('orders/<int:pk>/pay/', views.pay, name='pay'),
    path('payments/khalti/', views.khalti_return, name='khalti_return'),
    path('payments/esewa/<int:pk>/', views.esewa_return, name='esewa_return'),
    path('', include('website.urls')),
    path('treks/', treks.trek_list, name='treks'),
    path('destinations/', treks.destinations, name='destinations'),
    path('destinations/<slug:slug>/', treks.destination, name='destination'),
    path('price-calculator/', treks.calculator, name='calculator'),
    path('treks/<int:pk>/', treks.trek, name='trek'),
    path('treks/<int:pk>/weather/', treks.weather, name='weather'),
    path('treks/<int:pk>/review/', views.write_review, {'kind': 'trek'}, name='trek_review'),
    path('treks/<int:pk>/book/', treks.book, name='book'),
    path('bookings/<uuid:token>/', treks.booking, name='booking'),
    path('bookings/<uuid:token>/invoice/', treks.booking_invoice, name='booking_invoice'),
    path('admin/', admin.site.urls),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)  # local only
