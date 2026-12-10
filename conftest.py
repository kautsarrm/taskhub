"""Fixture bersama untuk test Fase 1."""

from __future__ import annotations

import pytest
from django.core.cache import cache

from accounts.models import User, VerificationLevel
from catalog.models import Area, ProhibitedKeyword, TaskCategory


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def disable_https_redirect(settings):
    """Test client memakai HTTP, sedangkan produksi memaksa HTTPS.

    Tanpa ini, semua request pada CI (DJANGO_DEBUG=0) akan dijawab 301
    sebelum sampai ke view yang sedang diuji.
    """
    settings.SECURE_SSL_REDIRECT = False
    settings.SECURE_HSTS_SECONDS = 0


@pytest.fixture
def levels(db):
    data = [
        (0, 'Belum terverifikasi', 0, 0, False, False),
        (1, 'Dasar', 100_000, 3, False, False),
        (2, 'Teridentifikasi', 2_000_000, 10, True, True),
        (3, 'Terverifikasi lanjut', 10_000_000, 25, True, True),
    ]
    for level, name, max_value, max_active, can_withdraw, kyc in data:
        VerificationLevel.objects.update_or_create(
            level=level,
            defaults={
                'name': name,
                'max_task_value': max_value,
                'max_active_tasks': max_active,
                'can_withdraw': can_withdraw,
                'requires_kyc': kyc,
            },
        )
    return VerificationLevel.objects.all()


@pytest.fixture
def make_user(levels):
    counter = {'n': 0}

    def _make(email: str | None = None, level: int = 1, **kwargs):
        counter['n'] += 1
        email = email or f'user{counter["n"]}@example.com'
        defaults = {
            'verification_level': level,
            'email_verified': level >= 1,
            'phone_verified': level >= 1,
        }
        defaults.update(kwargs)
        user = User.objects.create_user(
            email=email, password='TestPassword123!', **defaults
        )
        if not user.phone_last4:
            user.set_phone(f'08123456{counter["n"]:04d}')
            user.save(update_fields=['phone_enc', 'phone_hash', 'phone_last4'])
        return user

    return _make


@pytest.fixture
def category(db):
    return TaskCategory.objects.create(
        name='Antar & Logistik',
        slug='antar-logistik',
        risk_level=TaskCategory.RiskLevel.LOW,
        min_verification_level=1,
    )


@pytest.fixture
def area(db):
    return Area.objects.create(
        name='Tebet', city='Jakarta Selatan', province='DKI Jakarta'
    )


@pytest.fixture
def illegal_keyword(db):
    return ProhibitedKeyword.objects.create(
        pattern='sabu',
        kind=ProhibitedKeyword.Kind.ILLEGAL,
        severity=ProhibitedKeyword.Severity.HIGH,
    )
