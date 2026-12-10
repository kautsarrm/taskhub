"""Rate limiter sederhana berbasis cache.

Untuk satu proses development, LocMemCache cukup. Di produksi, arahkan
CACHES ke Redis agar limit berlaku lintas worker.
"""

from __future__ import annotations

import time

from django.core.cache import cache


def parse_spec(spec: str) -> tuple[int, int]:
    count, window = spec.split('/', 1)
    return int(count), int(window)


def hit(key: str, spec: str) -> bool:
    """Catat satu percobaan. Return True bila masih di bawah limit."""
    limit, window = parse_spec(spec)
    bucket = int(time.time() // window)
    cache_key = f'ratelimit:{key}:{bucket}'
    cache.add(cache_key, 0, timeout=window + 2)
    try:
        count = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, timeout=window + 2)
        count = 1
    return count <= limit


def is_limited(key: str, spec: str) -> bool:
    """Cek tanpa menambah counter."""
    limit, window = parse_spec(spec)
    bucket = int(time.time() // window)
    count = cache.get(f'ratelimit:{key}:{bucket}', 0)
    return count >= limit


def client_ip(request) -> str:
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '0.0.0.0')
