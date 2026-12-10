from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from accounts.models import OTPCode, User, UserProfile
from accounts.services import (
    issue_email_verification,
    issue_otp,
    verify_email_token,
    verify_otp,
)


pytestmark = pytest.mark.django_db


def test_registration_creates_account_and_redirects_to_phone_verification(client, levels):
    response = client.post(
        reverse('accounts:register'),
        {
            'email': 'baru@example.com',
            'phone': '081298765432',
            'display_name': 'Pengguna Baru',
            'city': 'Bandung',
            'password1': 'SangatRahasia123!',
            'password2': 'SangatRahasia123!',
            'accept_terms': 'on',
        },
    )

    assert response.status_code == 302
    assert response.url == reverse('accounts:verify_phone')
    user = User.objects.get(email='baru@example.com')
    assert user.phone == '+6281298765432'
    assert user.profile.display_name == 'Pengguna Baru'
    assert user.profile.accepted_terms_at is not None
    assert user.email_verified is False
    assert user.phone_verified is False


def test_phone_is_encrypted_and_hash_is_deterministic(make_user):
    user = make_user(level=1)
    assert user.phone.startswith('+62')
    assert '62812' not in user.phone_enc
    assert user.phone_last4 == user.phone[-4:]

    from core.crypto import hash_value

    assert user.phone_hash == hash_value(user.phone, 'phone')


def test_otp_verification_raises_level_to_one(make_user):
    user = make_user(level=0)
    user.email_verified = True
    user.save(update_fields=['email_verified'])

    code = issue_otp(user, OTPCode.Purpose.PHONE_VERIFY)
    ok, message = verify_otp(user, OTPCode.Purpose.PHONE_VERIFY, code)

    user.refresh_from_db()
    assert ok, message
    assert user.phone_verified is True
    assert user.verification_level == 1


def test_otp_locks_after_max_attempts(make_user):
    user = make_user(level=0, verification_level=0)
    code = issue_otp(user, OTPCode.Purpose.PHONE_VERIFY)

    for _ in range(5):
        ok, _ = verify_otp(user, OTPCode.Purpose.PHONE_VERIFY, '000000')
        assert ok is False

    ok, message = verify_otp(user, OTPCode.Purpose.PHONE_VERIFY, code)
    assert ok is False
    assert 'Terlalu banyak' in message


def test_email_verification_token_verifies_user_and_recalculates_level(make_user):
    user = make_user(level=0)
    user.email_verified = False
    user.phone_verified = True  # HP sudah terverifikasi; email melengkapi syarat level 1
    user.save(update_fields=['email_verified', 'phone_verified'])

    link = issue_email_verification(user)
    token = parse_qs(urlparse(link).query)['token'][0]
    verified = verify_email_token(token)

    verified.refresh_from_db()
    assert verified.email_verified is True
    assert verified.verification_level == 1


@override_settings(LOGIN_RATE_LIMIT='2/900')
def test_login_is_rate_limited_by_email_and_ip(client, levels):
    cache.clear()
    url = reverse('accounts:login')
    payload = {'username': 'tidak-ada@example.com', 'password': 'salah'}

    first = client.post(url, payload)
    second = client.post(url, payload)
    third = client.post(url, payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 200
    assert 'Terlalu banyak percobaan masuk' in third.content.decode()


def test_profile_is_created_for_every_user(make_user):
    user = make_user()
    assert UserProfile.objects.filter(user=user).exists()
