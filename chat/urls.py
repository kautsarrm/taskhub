from django.urls import path

from . import views

app_name = 'chat'

urlpatterns = [
    path('', views.thread_list, name='list'),
    path('start/<int:task_id>/', views.start_thread_view, name='start'),
    path('<int:pk>/', views.thread_detail, name='detail'),
    path('<int:pk>/report/', views.report_thread, name='report'),
    path('<int:pk>/block/', views.block_user, name='block'),
    path('<int:pk>/unblock/', views.unblock_user, name='unblock'),
]
