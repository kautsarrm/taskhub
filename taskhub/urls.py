"""
URL configuration for taskhub project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
"""
from django.contrib import admin
from django.urls import include, path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('health', views.health, name='health'),
    path('health/', views.health, name='health_slash'),
    path('', include('tasks.urls')),
    path('accounts/login/', views.TaskHubLoginView.as_view(), name='login'),
    path('accounts/logout/', views.TaskHubLogoutView.as_view(), name='logout'),
    path('accounts/register/', views.register, name='register'),
    path('admin/', admin.site.urls),
]
