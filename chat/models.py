from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from core.crypto import decrypt, encrypt


class ChatThread(models.Model):
    """Ruang negosiasi antara pembuat task dan satu pelaksana.

    Satu task bisa punya banyak thread (banyak calon pelaksana), tetapi
    hanya satu yang boleh berlanjut ke perjanjian pada Fase 2.
    """

    task = models.ForeignKey(
        'tasks.Task', on_delete=models.CASCADE, related_name='threads'
    )
    initiator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='threads_started',
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='threads_received',
    )
    is_closed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        verbose_name = 'Thread chat'
        verbose_name_plural = 'Thread chat'
        constraints = [
            models.UniqueConstraint(
                fields=['task', 'initiator'], name='uniq_thread_per_task_initiator'
            ),
            models.CheckConstraint(
                condition=~Q(initiator=models.F('owner')),
                name='thread_not_self',
            ),
        ]
        indexes = [
            models.Index(fields=['owner', 'updated_at']),
            models.Index(fields=['initiator', 'updated_at']),
        ]

    def __str__(self) -> str:
        return f'Chat {self.task.title}'

    def has_member(self, user) -> bool:
        return bool(
            user
            and user.is_authenticated
            and user.pk in (self.initiator_id, self.owner_id)
        )

    @property
    def other_participant_for(self):
        def _resolve(user):
            if not user or not user.is_authenticated:
                return None
            return self.owner if user.pk == self.initiator_id else self.initiator

        return _resolve


class ChatParticipant(models.Model):
    thread = models.ForeignKey(
        ChatThread, on_delete=models.CASCADE, related_name='participants'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='chat_participations',
    )
    last_read_at = models.DateTimeField(null=True, blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Peserta chat'
        verbose_name_plural = 'Peserta chat'
        constraints = [
            models.UniqueConstraint(
                fields=['thread', 'user'], name='uniq_chat_participant'
            )
        ]

    def __str__(self) -> str:
        return f'{self.user.email} di {self.thread_id}'


class ChatMessage(models.Model):
    """Pesan chat tersimpan terenkripsi; admin dapat membuka dengan audit log."""

    thread = models.ForeignKey(
        ChatThread, on_delete=models.CASCADE, related_name='messages'
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='chat_messages',
    )
    body_enc = models.TextField()
    is_flagged = models.BooleanField(default=False)
    is_hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = 'Pesan chat'
        verbose_name_plural = 'Pesan chat'
        indexes = [models.Index(fields=['thread', 'created_at'])]

    def __str__(self) -> str:
        return f'Pesan #{self.pk} di thread {self.thread_id}'

    @property
    def body(self) -> str:
        return decrypt(self.body_enc)

    def set_body(self, value: str) -> None:
        self.body_enc = encrypt(value)


class ChatAccessLog(models.Model):
    """Catatan setiap kali staf membuka isi percakapan privat."""

    thread = models.ForeignKey(
        ChatThread, on_delete=models.CASCADE, related_name='access_logs'
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='chat_access_logs',
    )
    reason = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Log akses chat'
        verbose_name_plural = 'Log akses chat'
        indexes = [models.Index(fields=['thread', 'created_at'])]

    def __str__(self) -> str:
        return f'Akses thread {self.thread_id} oleh {self.actor_id}'
