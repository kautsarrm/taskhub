"""Utilitas kriptografi untuk data sensitif.

Catatan keamanan:
- Enkripsi field memakai Fernet (AES-128-CBC + HMAC) dengan kunci dari env.
- Hash untuk pencarian/uniqueness memakai HMAC-SHA256 dengan pepper server.
- Jangan pernah menulis plaintext NIK/lokasi ke log atau database.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = settings.FIELD_ENCRYPTION_KEY
    if isinstance(key, str):
        key = key.encode()
    return Fernet(key)


def encrypt(value: str | None) -> str:
    if not value:
        return ''
    return _fernet().encrypt(value.encode('utf-8')).decode('ascii')


def decrypt(value: str | None) -> str:
    if not value:
        return ''
    try:
        return _fernet().decrypt(value.encode('ascii')).decode('utf-8')
    except (InvalidToken, ValueError):
        return ''


def hash_value(value: str, purpose: str) -> str:
    """Hash deterministik untuk uniqueness tanpa menyimpan nilai asli."""
    normalized = value.strip().lower()
    message = f'{purpose}:{normalized}'.encode('utf-8')
    return hmac.new(
        settings.HASH_PEPPER.encode('utf-8'), message, hashlib.sha256
    ).hexdigest()


def normalize_phone(raw: str) -> str:
    """Normalisasi nomor Indonesia ke format +62xxxxxxxxxx."""
    digits = re.sub(r'\D', '', raw or '')
    if digits.startswith('0'):
        digits = '62' + digits[1:]
    elif digits.startswith('8'):
        digits = '62' + digits
    elif digits.startswith('620'):
        digits = '62' + digits[3:]
    if not digits.startswith('62'):
        raise ValueError('Nomor HP harus nomor Indonesia (08xx / +62).')
    if not 10 <= len(digits) <= 15:
        raise ValueError('Panjang nomor HP tidak valid.')
    return '+' + digits


def mask_phone(phone: str) -> str:
    if not phone:
        return ''
    digits = re.sub(r'\D', '', phone)
    if len(digits) < 4:
        return '****'
    return f'****{digits[-4:]}'
