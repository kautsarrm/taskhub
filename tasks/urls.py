from django.urls import path

from . import views

urlpatterns = [
    path('search/', views.search, name='search'),
    path('users/<str:username>/', views.profile_detail, name='profile'),
    path('tasks/new/', views.create_task, name='task_create'),
    path('chats/', views.inbox, name='inbox'),
    path('tasks/<int:pk>/chat/', views.task_chat, name='task_chat'),
    path(
        'tasks/<int:task_pk>/chat/<int:pk>/',
        views.conversation_detail,
        name='conversation_detail',
    ),
    path(
        'tasks/<int:task_pk>/chat/<int:pk>/messages/',
        views.conversation_messages,
        name='conversation_messages',
    ),
    path('tasks/<int:pk>/take/', views.take_task, name='task_take'),
    path('tasks/<int:pk>/submit/', views.submit_task, name='task_submit'),
    path('tasks/<int:pk>/approve/', views.approve_task, name='task_approve'),
    path('tasks/<int:pk>/reject/', views.reject_task, name='task_reject'),
    path('tasks/<int:pk>/cancel/', views.cancel_task, name='task_cancel'),
    path('tasks/<int:pk>/abandon/', views.abandon_task, name='task_abandon'),
]
