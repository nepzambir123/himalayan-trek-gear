from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path

from shop import views
from treks import views as treks

urlpatterns = [
    path('', views.home, name='home'),
    path('shop/', views.shop, name='shop'),
    path('product/<int:pk>/', views.product, name='product'),
    path('cart/', views.cart, name='cart'),
    path('cart/add/<int:pk>/', views.cart_add, name='cart_add'),
    path('cart/update/', views.cart_update, name='cart_update'),
    path('checkout/', views.checkout, name='checkout'),
    path('account/', views.account, name='account'),
    path('account/signup/', views.signup, name='signup'),
    path('account/login/', auth.LoginView.as_view(redirect_authenticated_user=True), name='login'),
    path('account/logout/', auth.LogoutView.as_view(), name='logout'),
    path('orders/<int:pk>/', views.order, name='order'),
    path('orders/<int:pk>/pay/', views.pay, name='pay'),
    path('payments/khalti/', views.khalti_return, name='khalti_return'),
    path('treks/', treks.trek_list, name='treks'),
    path('treks/<int:pk>/', treks.trek, name='trek'),
    path('treks/<int:pk>/book/', treks.book, name='book'),
    path('bookings/<uuid:token>/', treks.booking, name='booking'),
    path('admin/', admin.site.urls),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)  # local only
