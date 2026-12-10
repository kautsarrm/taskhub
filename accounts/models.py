from __future__ import annotations

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models import Q

from core.crypto import decrypt, encrypt, hash_value, normalize_phone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        if not email:
            raise ValueError('Email wajib diisi.')
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', User.Role.SUPERADMIN)
        extra_fields.setdefault('status', User.Status.ACTIVE)
        extra_fields.setdefault('email_verified', True)
        extra_fields.setdefault('phone_verified', True)
        extra_fields.setdefault('verification_level', 3)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser harus is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser harus is_superuser=True.')

        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Satu akun = satu identitas. Login memakai email."""

    class Role(models.TextChoices):
        USER = 'user', 'Pengguna'
        SUPPORT = 'support', 'Support'
        MODERATOR = 'moderator', 'Moderator'
        FINANCE = 'finance', 'Finance'
        SUPERADMIN = 'superadmin', 'Superadmin'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Aktif'
        SUSPENDED = 'suspended', 'Dibekukan sementara'
        BANNED = 'banned', 'Diblokir permanen'

    username = None
    email = models.EmailField('email', unique=True, db_index=True)

    # Nomor HP disimpan terenkripsi; hash dipakai untuk pencarian & uniqueness.
    phone_enc = models.TextField('nomor HP terenkripsi', blank=True)
    phone_hash = models.CharField(
        'hash nomor HP', max_length=64, unique=True, null=True, blank=True
    )
    phone_last4 = models.CharField(max_length=4, blank=True)
    phone_verified = models.BooleanField(default=False)

    email_verified = models.BooleanField(default=False)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.USER)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ACTIVE
    )
    verification_level = models.PositiveSmallIntegerField(default=0)
    reputation_score = models.IntegerField(default=0)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta:
        verbose_name = 'Pengguna'
        verbose_name_plural = 'Pengguna'

    def __str__(self) -> str:
        return self.email

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def phone(self) -> str:
        return decrypt(self.phone_enc)

    def set_phone(self, raw: str) -> str:
        normalized = normalize_phone(raw)
        self.phone_enc = encrypt(normalized)
        self.phone_hash = hash_value(normalized, 'phone')
        self.phone_last4 = normalized[-4:]
        return normalized

    @property
    def display_name(self) -> str:
        profile = getattr(self, 'profile', None)
        if profile and profile.display_name:
            return profile.display_name
        return self.email.split('@')[0]

    @property
    def is_active_account(self) -> bool:
        return self.status == self.Status.ACTIVE

    @property
    def masked_phone(self) -> str:
        return f'****{self.phone_last4}' if self.phone_last4 else ''


class UserProfile(models.Model):
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name='profile', primary_key=True
    )
    display_name = models.CharField(max_length=60)
    city = models.CharField(max_length=80, blank=True)
    bio = models.TextField(blank=True)
    accepted_terms_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Profil pengguna'
        verbose_name_plural = 'Profil pengguna'

    def __str__(self) -> str:
        return f'{self.display_name} ({self.user.email})'


class VerificationLevel(models.Model):
    """Batas kemampuan tiap level verifikasi."""

    level = models.PositiveSmallIntegerField(unique=True)
    name = models.CharField(max_length=60)
    max_task_value = models.PositiveIntegerField(default=0)
    max_active_tasks = models.PositiveSmallIntegerField(default=0)
    can_withdraw = models.BooleanField(default=False)
    daily_withdraw_limit = models.PositiveIntegerField(default=0)
    requires_kyc = models.BooleanField(default=False)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['level']
        verbose_name = 'Level verifikasi'
        verbose_name_plural = 'Level verifikasi'

    def __str__(self) -> str:
        return f'Level {self.level} - {self.name}'


class UserVerification(models.Model):
    class Type(models.TextChoices):
        EMAIL = 'email', 'Email'
        PHONE = 'phone', 'Nomor HP'
        KTP = 'ktp', 'KTP'
        SELFIE = 'selfie', 'Selfie'
        ADDRESS = 'address', 'Alamat'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Menunggu'
        VERIFIED = 'verified', 'Terverifikasi'
        REJECTED = 'rejected', 'Ditolak'

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='verifications'
    )
    type = models.CharField(max_length=20, choices=Type.choices)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    provider = models.CharField(max_length=60, blank=True)
    provider_ref = models.CharField(max_length=120, blank=True)
    doc_key = models.TextField(blank=True)
    ktp_hash = models.CharField(max_length=64, blank=True, null=True)
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_verifications',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Verifikasi pengguna'
        verbose_name_plural = 'Verifikasi pengguna'
        constraints = [
            models.UniqueConstraint(
                fields=['ktp_hash'],
                condition=Q(
                    ktp_hash__isnull=False,
                    type='ktp',
                    status='verified',
                ),
                name='uniq_verified_ktp_hash',
            )
        ]
        indexes = [models.Index(fields=['user', 'type', 'status'])]

    def __str__(self) -> str:
        return f'{self.user.email} - {self.get_type_display()} ({self.get_status_display()})'


class OTPCode(models.Model):
    class Purpose(models.TextChoices):
        PHONE_VERIFY = 'phone_verify', 'Verifikasi nomor HP'
        LOGIN = 'login', 'Login'
        WITHDRAW = 'withdraw', 'Penarikan dana'

    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='otp_codes'
    )
    purpose = models.CharField(max_length=30, choices=Purpose.choices)
    phone_hash = models.CharField(max_length=64, db_index=True)
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    ip_hash = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Kode OTP'
        verbose_name_plural = 'Kode OTP'
        indexes = [models.Index(fields=['phone_hash', 'purpose', 'consumed_at'])]

    def __str__(self) -> str:
        return f'OTP {self.get_purpose_display()} (****{self.phone_hash[-4:]})'


class Device(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='devices')
    fingerprint_hash = models.CharField(max_length=64)
    ip_hash = models.CharField(max_length=64, blank=True)
    user_agent_hash = models.CharField(max_length=64, blank=True)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    is_trusted = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'Perangkat'
        verbose_name_plural = 'Perangkat'
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'fingerprint_hash'], name='uniq_user_device'
            )
        ]

    def __str__(self) -> str:
        return f'{self.user.email} - {self.fingerprint_hash[:12]}'


class UserBlock(models.Model):
    blocker = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='blocks_made'
    )
    blocked = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='blocks_received'
    )
    reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Blokir pengguna'
        verbose_name_plural = 'Blokir pengguna'
        constraints = [
            models.UniqueConstraint(
                fields=['blocker', 'blocked'], name='uniq_block_pair'
            ),
            models.CheckConstraint(
                condition=~Q(blocker=models.F('blocked')),
                name='block_not_self',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.blocker.email} memblokir {self.blocked.email}'
