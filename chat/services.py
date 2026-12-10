from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import UserBlock
from audit.services import log_action
from moderation.models import ModerationFlag
from moderation.services import (
    create_flags,
    has_blocked,
    scan_text,
    should_block_message,
)

from .models import ChatMessage, ChatParticipant, ChatThread


@transaction.atomic
def start_thread(task, initiator) -> ChatThread:
    if task.creator_id == initiator.pk:
        raise ValidationError('Kamu tidak bisa memulai chat pada task sendiri.')
    if task.status not in ('published', 'negotiating'):
        raise ValidationError('Task ini sudah tidak menerima negosiasi.')
    if not task.is_publicly_visible:
        raise ValidationError('Task ini sedang tidak tersedia.')
    if initiator.verification_level < 1:
        raise ValidationError('Verifikasi email dan nomor HP dulu untuk bernegosiasi.')
    if has_blocked(task.creator, initiator) or has_blocked(initiator, task.creator):
        raise ValidationError('Tidak dapat memulai chat dengan pengguna ini.')

    thread, created = ChatThread.objects.get_or_create(
        task=task,
        initiator=initiator,
        defaults={'owner': task.creator},
    )
    if created:
        ChatParticipant.objects.bulk_create(
            [
                ChatParticipant(thread=thread, user=initiator),
                ChatParticipant(thread=thread, user=task.creator),
            ]
        )
        if task.status == 'published':
            task.status = 'negotiating'
            task.row_version += 1
            task.save(update_fields=['status', 'row_version', 'updated_at'])
        log_action(
            actor=initiator,
            action='chat.thread_start',
            obj=thread,
            after={'task': task.pk},
        )
    return thread


def post_message(thread: ChatThread, sender, body: str) -> ChatMessage:
    body = (body or '').strip()
    if not body:
        raise ValidationError('Pesan tidak boleh kosong.')
    if len(body) > 2000:
        raise ValidationError('Pesan maksimal 2000 karakter.')
    if not thread.has_member(sender):
        raise ValidationError('Kamu bukan peserta percakapan ini.')
    if thread.is_closed:
        raise ValidationError('Percakapan ini sudah ditutup.')

    counterpart = thread.owner if sender.pk == thread.initiator_id else thread.initiator
    if UserBlock.objects.filter(blocker=counterpart, blocked=sender).exists():
        raise ValidationError('Pesan tidak dapat dikirim.')
    if UserBlock.objects.filter(blocker=sender, blocked=counterpart).exists():
        raise ValidationError('Buka blokir pengguna ini terlebih dahulu.')

    matches = scan_text(body, kinds={'illegal', 'payment', 'contact', 'credential'})
    if should_block_message(matches):
        # Pesan tidak disimpan. Catat percobaan agar bisa ditinjau admin.
        # Penting: logging dilakukan di luar transaksi atomic agar tidak ikut rollback.
        log_action(
            actor=sender,
            action='chat.block_credential_request',
            obj=thread,
            reason='Pesan diblokir oleh filter OTP/kredensial',
            after={'matched': [match.pattern for match in matches]},
        )
        raise ValidationError(
            'Pesan diblokir karena meminta OTP, kata sandi, atau data sensitif. '
            'Jangan pernah membagikan kode kepada siapa pun.'
        )

    with transaction.atomic():
        message = ChatMessage(thread=thread, sender=sender)
        message.set_body(body)
        message.is_flagged = bool(matches)
        message.save()

        if matches:
            create_flags(ModerationFlag.SourceType.CHAT_MESSAGE, message.pk, matches)

        thread.updated_at = timezone.now()
        thread.save(update_fields=['updated_at'])
    return message


def mark_read(thread: ChatThread, user) -> None:
    ChatParticipant.objects.filter(thread=thread, user=user).update(
        last_read_at=timezone.now()
    )
