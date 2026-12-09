from django.contrib import admin

from .models import CreditTransaction, Profile, Task


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'credits')
    search_fields = ('user__username',)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'creator', 'worker', 'reward', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('title', 'description', 'creator__username', 'worker__username')


@admin.register(CreditTransaction)
class CreditTransactionAdmin(admin.ModelAdmin):
    list_display = ('user', 'amount', 'description', 'task', 'created_at')
    list_filter = ('user',)
    search_fields = ('description', 'user__username')
