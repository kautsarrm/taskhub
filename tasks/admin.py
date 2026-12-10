from __future__ import annotations

from django.contrib import admin, messages
from django.utils import timezone

from audit.services import log_action

from .models import Task, TaskReport


class TaskReportInline(admin.TabularInline):
    model = TaskReport
    extra = 0
    can_delete = False
    fields = ('reporter', 'reason', 'status', 'created_at')
    readonly_fields = ('reporter', 'reason', 'status', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'creator',
        'category',
        'area',
        'budget',
        'status',
        'risk_level',
        'report_count',
        'is_hidden',
        'published_at',
    )
    list_filter = ('status', 'category', 'area', 'risk_level', 'is_hidden')
    search_fields = ('title', 'public_description', 'creator__email')
    readonly_fields = (
        'report_count',
        'published_at',
        'expires_at',
        'created_at',
        'updated_at',
        'row_version',
    )
    inlines = [TaskReportInline]
    date_hierarchy = 'created_at'
    actions = ('hide_tasks', 'unhide_tasks', 'cancel_tasks')

    def get_fields(self, request, obj=None):
        return (
            'creator',
            'category',
            'area',
            'title',
            'public_description',
            'location_hint',
            'budget',
            'status',
            'risk_level',
            'is_hidden',
            'hidden_until',
            'report_count',
            'published_at',
            'expires_at',
            'created_at',
            'updated_at',
            'row_version',
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        log_action(
            actor=request.user,
            action='admin.task.update' if change else 'admin.task.create',
            obj=obj,
            after={'status': obj.status, 'is_hidden': obj.is_hidden},
            reason='Perubahan dari Django admin',
            request=request,
        )

    @admin.action(description='Sembunyikan task terpilih')
    def hide_tasks(self, request, queryset):
        count = queryset.update(is_hidden=True, hidden_until=None)
        for task in queryset:
            log_action(
                actor=request.user,
                action='admin.task.hide',
                obj=task,
                reason='Aksi admin',
                request=request,
            )
        self.message_user(request, f'{count} task disembunyikan.', messages.SUCCESS)

    @admin.action(description='Tampilkan kembali task terpilih')
    def unhide_tasks(self, request, queryset):
        count = queryset.update(is_hidden=False, hidden_until=None)
        self.message_user(request, f'{count} task ditampilkan kembali.', messages.SUCCESS)

    @admin.action(description='Batalkan task terpilih')
    def cancel_tasks(self, request, queryset):
        count = queryset.update(status=Task.Status.CANCELLED, updated_at=timezone.now())
        self.message_user(request, f'{count} task dibatalkan.', messages.SUCCESS)


@admin.register(TaskReport)
class TaskReportAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'task', 'reporter', 'reason', 'status', 'reviewed_by')
    list_filter = ('status', 'reason')
    search_fields = ('task__title', 'reporter__email', 'note')
    readonly_fields = ('created_at', 'reviewed_at')
    actions = ('mark_reviewed', 'mark_dismissed')

    @admin.action(description='Tandai sudah ditinjau')
    def mark_reviewed(self, request, queryset):
        queryset.update(
            status=TaskReport.Status.REVIEWED,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )
        self.message_user(request, f'{queryset.count()} laporan ditinjau.', messages.SUCCESS)

    @admin.action(description='Abaikan laporan')
    def mark_dismissed(self, request, queryset):
        queryset.update(
            status=TaskReport.Status.DISMISSED,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )
        self.message_user(request, f'{queryset.count()} laporan diabaikan.', messages.SUCCESS)
