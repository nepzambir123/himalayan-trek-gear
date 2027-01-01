from django.urls import path

from . import views

urlpatterns = [
    path('about/', views.about, name='about'),
    path('faq/', views.faqs, name='faqs'),
    path('gallery/', views.gallery, name='gallery'),
    path('contact/', views.contact, name='contact'),
    path('robots.txt', views.robots),
    path('blog/', views.blog, name='blog'),
    path('blog/<slug:slug>/', views.post, name='post'),
    path('newsletter/', views.subscribe, name='subscribe'),
    path('newsletter/stop/<uuid:token>/', views.unsubscribe, name='unsubscribe'),
]
