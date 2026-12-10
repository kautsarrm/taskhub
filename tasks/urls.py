from django.urls import path

from . import views

app_name = 'tasks'

urlpatterns = [
    path('', views.task_list, name='list'),
    path('mine/', views.my_tasks, name='mine'),
    path('new/', views.task_create, name='create'),
    path('<int:pk>/', views.task_detail, name='detail'),
    path('<int:pk>/edit/', views.task_edit, name='edit'),
    path('<int:pk>/publish/', views.task_publish, name='publish'),
    path('<int:pk>/cancel/', views.task_cancel, name='cancel'),
    path('<int:pk>/report/', views.task_report, name='report'),
]
