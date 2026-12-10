from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from catalog.models import Area, TaskCategory
from core.crypto import decrypt, encrypt


class TaskQuerySet(models.QuerySet):
    def public(self):
        now = timezone.now()
        return self.filter(
            status__in=[Task.Status.PUBLISHED, Task.Status.NEGOTIATING],
            is_hidden=False,
        ).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now),
            Q(hidden_until__isnull=True) | Q(hidden_until__lt=now),
        )


class Task(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        PUBLISHED = 'published', 'Terbuka'
        NEGOTIATING = 'negotiating', 'Negosiasi'
        AGREED = 'agreed', 'Sepakat'
        IN_PROGRESS = 'in_progress', 'Dikerjakan'
        HANDED_OVER = 'handed_over', 'Menunggu konfirmasi'
        COMPLETED = 'completed', 'Selesai'
        CANCELLED = 'cancelled', 'Dibatalkan'
        EXPIRED = 'expired', 'Kedaluwarsa'
        DISPUTED = 'disputed', 'Sengketa'
        RESOLVED = 'resolved', 'Diputuskan'

    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_tasks',
    )
    category = models.ForeignKey(
        TaskCategory, on_delete=models.PROTECT, related_name='tasks'
    )
    area = models.ForeignKey(Area, on_delete=models.PROTECT, related_name='tasks')

    title = models.CharField(max_length=120)
    public_description = models.TextField()
    private_instructions_enc = models.TextField(blank=True)
    location_enc = models.TextField(blank=True)
    location_hint = models.CharField(
        max_length=140,
        blank=True,
        help_text='Petunjuk lokasi publik, mis. "dekat stasiun MRT".',
    )
    budget = models.PositiveIntegerField(
        help_text='Perkiraan nilai task dalam Rupiah.'
    )

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    risk_level = models.CharField(
        max_length=20,
        choices=TaskCategory.RiskLevel.choices,
        default=TaskCategory.RiskLevel.LOW,
    )
    report_count = models.PositiveIntegerField(default=0)
    is_hidden = models.BooleanField(default=False)
    hidden_until = models.DateTimeField(null=True, blank=True)

    published_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    row_version = models.PositiveIntegerField(default=0)

    objects = TaskQuerySet.as_manager()

    class Meta:
        ordering = ['-published_at', '-created_at']
        verbose_name = 'Task'
        verbose_name_plural = 'Task'
        indexes = [
            models.Index(fields=['status', 'is_hidden', 'published_at']),
            models.Index(fields=['category', 'area']),
            models.Index(fields=['creator', 'status']),
        ]

    def __str__(self) -> str:
        return f'{self.title} ({self.get_status_display()})'

    def get_absolute_url(self):
        return reverse('tasks:detail', args=[self.pk])

    @property
    def private_instructions(self) -> str:
        return decrypt(self.private_instructions_enc)

    def set_private_instructions(self, value: str) -> None:
        self.private_instructions_enc = encrypt(value)

    @property
    def location_detail(self) -> str:
        return decrypt(self.location_enc)

    def set_location_detail(self, value: str) -> None:
        self.location_enc = encrypt(value)

    @property
    def is_publicly_visible(self) -> bool:
        now = timezone.now()
        if self.is_hidden and (self.hidden_until is None or self.hidden_until > now):
            return False
        if self.expires_at and self.expires_at <= now:
            return False
        return self.status in (self.Status.PUBLISHED, self.Status.NEGOTIATING)

    def can_view_private(self, user) -> bool:
        if not user or not user.is_authenticated:
            return False
        if self.creator_id == user.pk:
            return True
        # Fase 2: pelaksana yang sudah terikat agreement boleh melihat.
        return False

    def save(self, *args, **kwargs):
        if self.creator_id and self.category_id and not self.risk_level:
            self.risk_level = self.category.risk_level
        super().save(*args, **kwargs)


class TaskReport(models.Model):
    class Reason(models.TextChoices):
        ILLEGAL = 'illegal', 'Barang/jasa ilegal'
        FRAUD = 'fraud', 'Penipuan'
        SAFETY = 'safety', 'Masalah keselamatan'
        SPAM = 'spam', 'Spam'
        OTHER = 'other', 'Lainnya'

    class Status(models.TextChoices):
        OPEN = 'open', 'Menunggu review'
        REVIEWED = 'reviewed', 'Sudah ditinjau'
        DISMISSED = 'dismissed', 'Diabaikan'

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='reports')
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='task_reports',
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
        related_name='task_reports_reviewed',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    action = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Laporan task'
        verbose_name_plural = 'Laporan task'
        constraints = [
            models.UniqueConstraint(
                fields=['task', 'reporter'], name='uniq_task_report_by_user'
            )
        ]
        indexes = [models.Index(fields=['status', 'created_at'])]

    def __str__(self) -> str:
        return f'{self.task.title} - {self.get_reason_display()}'
