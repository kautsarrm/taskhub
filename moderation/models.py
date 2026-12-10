from __future__ import annotations

from django.conf import settings
from django.db import models

from catalog.models import ProhibitedKeyword


class ModerationFlag(models.Model):
    class SourceType(models.TextChoices):
        TASK = 'task', 'Task'
        CHAT_MESSAGE = 'chat_message', 'Pesan chat'
        PROFILE = 'profile', 'Profil'

    class Status(models.TextChoices):
        OPEN = 'open', 'Menunggu review'
        REVIEWED = 'reviewed', 'Sudah ditinjau'
        DISMISSED = 'dismissed', 'Diabaikan'

    source_type = models.CharField(max_length=30, choices=SourceType.choices)
    source_id = models.BigIntegerField()
    keyword = models.ForeignKey(
        ProhibitedKeyword,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='flags',
    )
    pattern = models.CharField(max_length=200, blank=True)
    matched_text = models.CharField(max_length=300, blank=True)
    kind = models.CharField(
        max_length=20, choices=ProhibitedKeyword.Kind.choices, blank=True
    )
    severity = models.CharField(
        max_length=20, choices=ProhibitedKeyword.Severity.choices, blank=True
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='moderation_flags_reviewed',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    action = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Flag moderasi'
        verbose_name_plural = 'Flag moderasi'
        indexes = [
            models.Index(fields=['source_type', 'source_id']),
            models.Index(fields=['status', 'severity']),
        ]

    def __str__(self) -> str:
        return f'{self.source_type}#{self.source_id} - {self.kind or "flag"}'


class UserReport(models.Model):
    class Reason(models.TextChoices):
        HARASSMENT = 'harassment', 'Pelecehan / ancaman'
        FRAUD = 'fraud', 'Penipuan'
        ILLEGAL = 'illegal', 'Barang/jasa ilegal'
        SPAM = 'spam', 'Spam'
        SAFETY = 'safety', 'Masalah keselamatan'
        OTHER = 'other', 'Lainnya'

    class Status(models.TextChoices):
        OPEN = 'open', 'Menunggu review'
        RESOLVED = 'resolved', 'Selesai'
        DISMISSED = 'dismissed', 'Diabaikan'

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reports_made',
    )
    reported_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reports_received',
    )
    task = models.ForeignKey(
        'tasks.Task',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='user_reports',
    )
    thread = models.ForeignKey(
        'chat.ChatThread',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reports',
    )
    message = models.ForeignKey(
        'chat.ChatMessage',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reports',
    )
    reason = models.CharField(max_length=30, choices=Reason.choices)
    note = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reports_reviewed',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    resolution = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Laporan pengguna'
        verbose_name_plural = 'Laporan pengguna'
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(reporter=models.F('reported_user')),
                name='report_not_self',
            )
        ]
        indexes = [models.Index(fields=['status', 'created_at'])]

    def __str__(self) -> str:
        return f'{self.reporter.email} -> {self.reported_user.email} ({self.get_reason_display()})'
