from django.urls import path

from . import views

urlpatterns = [
    path('tasks/new/', views.create_task, name='task_create'),
    path('tasks/<int:pk>/take/', views.take_task, name='task_take'),
    path('tasks/<int:pk>/submit/', views.submit_task, name='task_submit'),
    path('tasks/<int:pk>/approve/', views.approve_task, name='task_approve'),
    path('tasks/<int:pk>/reject/', views.reject_task, name='task_reject'),
    path('tasks/<int:pk>/cancel/', views.cancel_task, name='task_cancel'),
    path('tasks/<int:pk>/abandon/', views.abandon_task, name='task_abandon'),
]
