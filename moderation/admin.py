from django.contrib import admin, messages
from django.utils import timezone

from audit.services import log_action

from .models import ModerationFlag, UserReport
from .services import review_flag


@admin.register(ModerationFlag)
class ModerationFlagAdmin(admin.ModelAdmin):
    list_display = (
        'created_at',
        'source_type',
        'source_id',
        'kind',
        'severity',
        'status',
        'reviewed_by',
    )
    list_filter = ('status', 'severity', 'kind', 'source_type')
    search_fields = ('matched_text', 'pattern', 'source_id')
    readonly_fields = ('created_at', 'reviewed_at', 'reviewed_by')
    actions = ('mark_reviewed', 'mark_dismissed')

    @admin.action(description='Tandai sudah ditinjau')
    def mark_reviewed(self, request, queryset):
        for flag in queryset:
            review_flag(flag, request.user, 'manual review', ModerationFlag.Status.REVIEWED)
            log_action(
                actor=request.user,
                action='admin.flag.review',
                obj=flag,
                reason='Review manual',
                request=request,
            )
        self.message_user(request, f'{queryset.count()} flag ditinjau.', messages.SUCCESS)

    @admin.action(description='Abaikan flag')
    def mark_dismissed(self, request, queryset):
        for flag in queryset:
            review_flag(flag, request.user, 'dismissed', ModerationFlag.Status.DISMISSED)
        self.message_user(request, f'{queryset.count()} flag diabaikan.', messages.SUCCESS)


@admin.register(UserReport)
class UserReportAdmin(admin.ModelAdmin):
    list_display = (
        'created_at',
        'reporter',
        'reported_user',
        'reason',
        'status',
        'reviewed_by',
    )
    list_filter = ('status', 'reason')
    search_fields = ('reporter__email', 'reported_user__email', 'note')
    readonly_fields = ('created_at', 'reviewed_at')
    actions = ('mark_resolved', 'mark_dismissed')

    @admin.action(description='Tandai laporan selesai')
    def mark_resolved(self, request, queryset):
        queryset.update(
            status=UserReport.Status.RESOLVED,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )
        self.message_user(request, f'{queryset.count()} laporan diselesaikan.', messages.SUCCESS)

    @admin.action(description='Abaikan laporan')
    def mark_dismissed(self, request, queryset):
        queryset.update(
            status=UserReport.Status.DISMISSED,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
        )
        self.message_user(request, f'{queryset.count()} laporan diabaikan.', messages.SUCCESS)
