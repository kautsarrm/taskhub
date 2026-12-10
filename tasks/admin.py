from django.contrib import admin

from .models import BalanceTransaction, Conversation, Message, Profile, Task


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'balance')
    search_fields = ('user__username',)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'creator', 'worker', 'reward', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('title', 'description', 'creator__username', 'worker__username')


@admin.register(BalanceTransaction)
class BalanceTransactionAdmin(admin.ModelAdmin):
    list_display = ('user', 'amount', 'description', 'task', 'created_at')
    list_filter = ('user',)
    search_fields = ('description', 'user__username')


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ('task', 'participant', 'created_at', 'updated_at')
    search_fields = ('task__title', 'participant__username')


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('conversation', 'sender', 'body', 'created_at')
    search_fields = ('body', 'sender__username', 'conversation__task__title')
