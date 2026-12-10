from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from .utils import format_rupiah

STARTING_BALANCE = 100_000


class Profile(models.Model):
    """Saldo rupiah milik setiap user."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    balance = models.PositiveIntegerField(
        default=STARTING_BALANCE,
        verbose_name='Saldo (Rp)',
    )

    def __str__(self):
        return f'{self.user.username} ({format_rupiah(self.balance)})'


class Task(models.Model):
    """Tugas yang dibuat seorang user dan bisa dikerjakan user lain."""

    class Status(models.TextChoices):
        OPEN = 'open', 'Terbuka'
        IN_PROGRESS = 'in_progress', 'Dikerjakan'
        SUBMITTED = 'submitted', 'Menunggu persetujuan'
        COMPLETED = 'completed', 'Selesai'
        CANCELLED = 'cancelled', 'Dibatalkan'

    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_tasks',
    )
    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_tasks',
    )
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    reward = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        help_text='Jumlah rupiah (Rp) yang diterima pengerja tugas.',
        verbose_name='Reward (Rp)',
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Tugas'
        verbose_name_plural = 'Tugas'

    def __str__(self):
        return f'{self.title} ({self.get_status_display()})'

    @property
    def is_open(self):
        return self.status == self.Status.OPEN

    @property
    def is_completed(self):
        return self.status == self.Status.COMPLETED


class BalanceTransaction(models.Model):
    """Catatan perpindahan saldo rupiah agar bisa diaudit."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='balance_transactions',
    )
    task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='balance_transactions',
    )
    amount = models.IntegerField(verbose_name='Nominal (Rp)')
    description = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Transaksi Saldo'
        verbose_name_plural = 'Transaksi Saldo'

    def __str__(self):
        return f'{self.user.username}: {format_rupiah(self.amount)}'


class Conversation(models.Model):
    """Ruang chat antara pembuat tugas dan satu user lain yang berminat."""

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='conversations',
    )
    participant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='task_conversations',
        help_text='User lain (bukan pembuat tugas) yang bernegosiasi.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        constraints = [
            models.UniqueConstraint(
                fields=['task', 'participant'],
                name='unique_conversation_per_task_participant',
            )
        ]
        verbose_name = 'Percakapan'
        verbose_name_plural = 'Percakapan'

    def __str__(self):
        return f'Chat {self.participant.username} · {self.task.title}'


class Message(models.Model):
    """Pesan di dalam percakapan sebuah tugas."""

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name='messages',
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='chat_messages',
    )
    body = models.CharField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'pk']
        verbose_name = 'Pesan'
        verbose_name_plural = 'Pesan'

    def __str__(self):
        return f'{self.sender.username}: {self.body[:40]}'

