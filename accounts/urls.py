from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('register/', views.register, name='register'),
    path('login/', views.RateLimitedLoginView.as_view(), name='login'),
    path('logout/', views.TaskHubLogoutView.as_view(), name='logout'),
    path('verify-email/', views.verify_email, name='verify_email'),
    path('verify-email/resend/', views.resend_email, name='resend_email'),
    path('verify-phone/', views.verify_phone, name='verify_phone'),
    path('verify-phone/resend/', views.resend_otp, name='resend_otp'),
    path('profile/', views.profile, name='profile'),
    path('profile/edit/', views.edit_profile, name='edit_profile'),
]
