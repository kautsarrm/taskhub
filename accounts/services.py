from __future__ import annotations

import logging
import secrets
from datetime import timedelta
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from core.crypto import hash_value, mask_phone, normalize_phone
from core.ratelimit import client_ip

from .models import Device, OTPCode, User, UserVerification, VerificationLevel

logger = logging.getLogger(__name__)

EMAIL_VERIFY_SALT = 'taskhub.email.verify'

ACTIVE_TASK_STATUSES = (
    'draft',
    'published',
    'negotiating',
    'agreed',
    'in_progress',
    'handed_over',
)


def get_verification_level(user: User) -> VerificationLevel | None:
    return VerificationLevel.objects.filter(level=user.verification_level).first()


def recalculate_verification_level(user: User) -> int:
    """Naikkan level otomatis berdasarkan verifikasi yang sah.

    Level tidak pernah turun otomatis; penurunan dilakukan admin.
    """
    computed = 0
    if user.email_verified and user.phone_verified:
        computed = 1
    if UserVerification.objects.filter(
        user=user, type=UserVerification.Type.KTP, status=UserVerification.Status.VERIFIED
    ).exists():
        computed = max(computed, 2)

    new_level = max(user.verification_level, computed)
    if new_level != user.verification_level:
        user.verification_level = new_level
        user.save(update_fields=['verification_level'])
    return user.verification_level


def active_task_count(user: User) -> int:
    from tasks.models import Task

    return Task.objects.filter(
        creator=user, status__in=ACTIVE_TASK_STATUSES
    ).count()


def can_create_task(
    user: User, category=None, budget: int = 0
) -> tuple[bool, str]:
    if not user.is_authenticated:
        return False, 'Silakan masuk terlebih dahulu.'
    if user.status != User.Status.ACTIVE:
        return False, 'Akun kamu sedang dibatasi. Hubungi admin.'
    level = get_verification_level(user)
    if level is None or level.max_task_value <= 0:
        return False, 'Verifikasi email dan nomor HP dulu untuk membuat task.'
    if category is not None:
        if not category.is_active:
            return False, 'Kategori ini sedang tidak tersedia.'
        if category.min_verification_level > user.verification_level:
            return False, 'Kategori ini membutuhkan level verifikasi yang lebih tinggi.'
    if budget and budget > level.max_task_value:
        return False, (
            f'Batas nilai task untuk level kamu adalah Rp{level.max_task_value:,}.'
            .replace(',', '.')
        )
    if active_task_count(user) >= level.max_active_tasks:
        return False, (
            f'Kamu sudah memiliki {level.max_active_tasks} task aktif. '
            'Selesaikan atau batalkan salah satu terlebih dahulu.'
        )
    return True, ''


def can_take_task(user: User, task) -> tuple[bool, str]:
    from tasks.models import Task

    if user.status != User.Status.ACTIVE:
        return False, 'Akun kamu sedang dibatasi.'
    if task.creator_id == user.id:
        return False, 'Kamu tidak bisa mengambil task milik sendiri.'
    if task.status not in (Task.Status.PUBLISHED, Task.Status.NEGOTIATING):
        return False, 'Task ini sudah tidak tersedia.'
    if user.verification_level < 1:
        return False, 'Verifikasi email dan nomor HP dulu untuk bernegosiasi.'
    if task.category.min_verification_level > user.verification_level:
        return False, 'Kategori task ini membutuhkan verifikasi lebih tinggi.'
    level = get_verification_level(user)
    if level and task.budget > level.max_task_value:
        return False, 'Nilai task melebihi batas level verifikasi kamu.'
    return True, ''


def issue_otp(
    user: User,
    purpose: str,
    phone: str | None = None,
    ip_hash: str = '',
) -> str:
    """Buat OTP baru, batalkan OTP lama, dan kirim ke pemilik nomor."""
    normalized = normalize_phone(phone or user.phone)
    phone_hash = hash_value(normalized, 'phone')
    code = f'{secrets.randbelow(1_000_000):06d}'

    with transaction.atomic():
        OTPCode.objects.filter(
            phone_hash=phone_hash,
            purpose=purpose,
            consumed_at__isnull=True,
        ).update(consumed_at=timezone.now())
        OTPCode.objects.create(
            user=user,
            purpose=purpose,
            phone_hash=phone_hash,
            code_hash=make_password(code),
            expires_at=timezone.now() + timedelta(minutes=settings.OTP_TTL_MINUTES),
            max_attempts=settings.OTP_MAX_ATTEMPTS,
            ip_hash=ip_hash,
        )

    # Di development, kode hanya muncul di console server/log. Di produksi,
    # ganti fungsi ini dengan provider SMS (mis. Twilio/Verihubs) dan jangan log kode.
    if settings.DEBUG:
        logger.warning(
            'OTP %s untuk %s: %s (berlaku %s menit)',
            purpose,
            mask_phone(normalized),
            code,
            settings.OTP_TTL_MINUTES,
        )
    else:
        logger.info(
            'OTP %s dibuat untuk %s (berlaku %s menit)',
            purpose,
            mask_phone(normalized),
            settings.OTP_TTL_MINUTES,
        )
        # TODO fase berikutnya: kirim via provider SMS terverifikasi.
    return code


def verify_otp(
    user: User, purpose: str, code: str, phone: str | None = None
) -> tuple[bool, str]:
    try:
        normalized = normalize_phone(phone or user.phone)
    except ValueError:
        return False, 'Nomor HP belum diatur dengan benar.'
    phone_hash = hash_value(normalized, 'phone')

    with transaction.atomic():
        otp = (
            OTPCode.objects.select_for_update()
            .filter(
                user=user,
                purpose=purpose,
                phone_hash=phone_hash,
                consumed_at__isnull=True,
            )
            .order_by('-created_at')
            .first()
        )
        if otp is None:
            return False, 'Kode tidak ditemukan. Minta kode baru.'
        if otp.expires_at < timezone.now():
            return False, 'Kode sudah kedaluwarsa. Minta kode baru.'
        if otp.attempts >= otp.max_attempts:
            return False, 'Terlalu banyak percobaan. Minta kode baru.'

        otp.attempts += 1
        if not check_password(code, otp.code_hash):
            otp.save(update_fields=['attempts'])
            return False, 'Kode salah. Periksa kembali.'

        otp.consumed_at = timezone.now()
        otp.save(update_fields=['consumed_at', 'attempts'])

        if purpose == OTPCode.Purpose.PHONE_VERIFY:
            user.phone_verified = True
            user.save(update_fields=['phone_verified'])
            UserVerification.objects.update_or_create(
                user=user,
                type=UserVerification.Type.PHONE,
                defaults={
                    'status': UserVerification.Status.VERIFIED,
                    'provider': 'otp',
                    'reviewed_at': timezone.now(),
                },
            )
            recalculate_verification_level(user)

    return True, 'Nomor HP berhasil diverifikasi.'


def issue_email_verification(user: User) -> str:
    token = signing.dumps(
        {'uid': user.pk, 'email': user.email},
        salt=EMAIL_VERIFY_SALT,
        compress=True,
    )
    link = (
        f'{settings.SITE_URL}{reverse("accounts:verify_email")}'
        f'?token={quote(token)}'
    )
    try:
        send_mail(
            'Verifikasi email TaskHub',
            (
                f'Halo {user.display_name},\n\n'
                'Klik tautan berikut untuk memverifikasi email kamu:\n'
                f'{link}\n\n'
                'Tautan berlaku 3 hari. Abaikan email ini jika kamu tidak mendaftar.'
            ),
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )
    except Exception:  # noqa: BLE001
        logger.exception('Gagal mengirim email verifikasi ke %s', user.email)
    if settings.DEBUG:
        logger.info('Link verifikasi email untuk %s: %s', user.email, link)
    return link


def verify_email_token(token: str) -> User:
    try:
        payload = signing.loads(
            token,
            salt=EMAIL_VERIFY_SALT,
            max_age=settings.EMAIL_VERIFICATION_MAX_AGE,
        )
    except signing.SignatureExpired as exc:
        raise ValueError('Tautan verifikasi sudah kedaluwarsa.') from exc
    except signing.BadSignature as exc:
        raise ValueError('Tautan verifikasi tidak valid.') from exc

    user = User.objects.filter(pk=payload.get('uid')).first()
    if user is None or user.email != payload.get('email'):
        raise ValueError('Tautan verifikasi tidak cocok dengan akun.')

    if not user.email_verified:
        user.email_verified = True
        user.save(update_fields=['email_verified'])
        UserVerification.objects.update_or_create(
            user=user,
            type=UserVerification.Type.EMAIL,
            defaults={
                'status': UserVerification.Status.VERIFIED,
                'provider': 'email_link',
                'reviewed_at': timezone.now(),
            },
        )
        recalculate_verification_level(user)
    return user


def record_device(user: User, request) -> Device:
    fingerprint_raw = '|'.join(
        [
            request.META.get('HTTP_USER_AGENT', ''),
            request.META.get('HTTP_ACCEPT_LANGUAGE', ''),
            request.META.get('HTTP_ACCEPT_ENCODING', ''),
        ]
    )
    device, _ = Device.objects.update_or_create(
        user=user,
        fingerprint_hash=hash_value(fingerprint_raw, 'device'),
        defaults={
            'ip_hash': hash_value(client_ip(request), 'ip'),
            'user_agent_hash': hash_value(
                request.META.get('HTTP_USER_AGENT', ''), 'user-agent'
            ),
        },
    )
    return device


def phone_hash_for(raw_phone: str) -> str:
    return hash_value(normalize_phone(raw_phone), 'phone')
