"""URL utama TaskHub."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from . import views

admin.site.site_header = 'TaskHub Admin'
admin.site.site_title = 'TaskHub Admin'
admin.site.index_title = 'Moderasi, verifikasi, dan operasional'

urlpatterns = [
    path('', views.home, name='home'),
    path('health/', views.health, name='health'),
    path('tasks/', include('tasks.urls')),
    path('accounts/', include('accounts.urls')),
    path('chat/', include('chat.urls')),
    path('admin/', admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
