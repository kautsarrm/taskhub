from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from audit.services import log_action
from moderation.models import ModerationFlag
from moderation.services import (
    create_flags,
    scan_text,
    should_block_task,
)

from .models import Task, TaskReport


def publish_task(task: Task, actor, request=None) -> Task:
    if task.creator_id != actor.pk:
        raise ValidationError('Hanya pembuat task yang bisa mempublish.')
    if task.status != Task.Status.DRAFT:
        raise ValidationError('Hanya draft yang bisa dipublish.')
    if not task.title.strip() or not task.public_description.strip():
        raise ValidationError('Judul dan deskripsi publik wajib diisi.')

    text = ' '.join(
        filter(
            None,
            [
                task.title,
                task.public_description,
                task.private_instructions,
                task.location_hint,
            ],
        )
    )
    matches = scan_text(
        text,
        kinds={'illegal', 'payment', 'contact'},
    )
    create_flags(ModerationFlag.SourceType.TASK, task.pk, matches)
    if should_block_task(matches):
        raise ValidationError(
            'Task ini terdeteksi mengandung barang/jasa ilegal. '
            'Perbaiki deskripsi atau hubungi admin.'
        )

    task.status = Task.Status.PUBLISHED
    task.published_at = timezone.now()
    task.expires_at = timezone.now() + timedelta(
        days=settings.TASK_LISTING_TTL_DAYS
    )
    task.risk_level = task.category.risk_level
    task.row_version += 1
    task.save(
        update_fields=[
            'status',
            'published_at',
            'expires_at',
            'risk_level',
            'row_version',
            'updated_at',
        ]
    )
    log_action(
        actor=actor,
        action='task.publish',
        obj=task,
        after={'status': task.status},
        request=request,
    )
    return task


def cancel_task(task: Task, actor, reason: str = '', request=None) -> Task:
    if task.creator_id != actor.pk:
        raise ValidationError('Hanya pembuat task yang bisa membatalkan.')
    if task.status not in (
        Task.Status.DRAFT,
        Task.Status.PUBLISHED,
        Task.Status.NEGOTIATING,
    ):
        raise ValidationError('Task ini tidak bisa dibatalkan pada status sekarang.')

    old_status = task.status
    task.status = Task.Status.CANCELLED
    task.row_version += 1
    task.save(update_fields=['status', 'row_version', 'updated_at'])
    log_action(
        actor=actor,
        action='task.cancel',
        obj=task,
        before={'status': old_status},
        after={'status': task.status},
        reason=reason,
        request=request,
    )
    return task


@transaction.atomic
def report_task(
    task: Task, reporter, reason: str, note: str = '', request=None
) -> TaskReport:
    if task.creator_id == reporter.pk:
        raise ValidationError('Kamu tidak bisa melaporkan task milik sendiri.')
    if TaskReport.objects.filter(task=task, reporter=reporter).exists():
        raise ValidationError('Kamu sudah pernah melaporkan task ini.')

    report = TaskReport.objects.create(
        task=task, reporter=reporter, reason=reason, note=note
    )
    Task.objects.filter(pk=task.pk).update(report_count=F('report_count') + 1)
    task.refresh_from_db(fields=['report_count', 'is_hidden', 'hidden_until'])

    if (
        task.report_count >= settings.TASK_REPORT_HIDE_THRESHOLD
        and task.status in (Task.Status.PUBLISHED, Task.Status.NEGOTIATING)
    ):
        task.is_hidden = True
        task.hidden_until = timezone.now() + timedelta(hours=24)
        task.save(update_fields=['is_hidden', 'hidden_until', 'updated_at'])
        log_action(
            actor=reporter,
            action='task.auto_hide',
            obj=task,
            reason=f'{task.report_count} laporan pengguna',
            request=request,
        )
    return report
