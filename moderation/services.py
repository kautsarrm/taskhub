"""Scanner kata kunci dan pembuatan flag moderasi."""

from __future__ import annotations

import re
from dataclasses import dataclass

from django.utils import timezone

from catalog.models import ProhibitedKeyword

from .models import ModerationFlag, UserReport

# Pola keras untuk kredensial. Sengaja spesifik agar tidak memblokir
# percakapan normal yang menyebut kata "password" tanpa konteks.
CREDENTIAL_PATTERNS = [
    re.compile(
        r'\b(kirim|kasih|beri|minta|share|bagikan)\b.{0,40}'
        r'\b(otp|password|kata\s+sandi|pin|kode\s+verifikasi)\b',
        re.IGNORECASE,
    ),
    re.compile(
        r'\b(otp|password|kata\s+sandi|pin|kode\s+verifikasi)\b.{0,25}\b\d{4,8}\b',
        re.IGNORECASE,
    ),
    re.compile(
        r'\b\d{4,8}\b.{0,25}\b(otp|password|kata\s+sandi|pin|kode\s+verifikasi)\b',
        re.IGNORECASE,
    ),
]

URL_RE = re.compile(r'(https?://|www\.)\S+', re.IGNORECASE)
PHONE_RE = re.compile(r'(?:\+62|62|0)8\d{7,12}')
BANK_RE = re.compile(r'\b\d{6,20}\b')
PAYMENT_WORDS = (
    'transfer',
    'rekening',
    'bayar di luar',
    'dp di luar',
    'gopay',
    'ovo',
    'dana',
    'shopeepay',
    'qris',
    'cod',
)
CONTACT_WORDS = ('whatsapp', 'wa.me', 'telegram', 'line', 'chat pribadi', 'dm')


@dataclass(frozen=True)
class TextMatch:
    kind: str
    severity: str
    pattern: str
    matched_text: str
    keyword: ProhibitedKeyword | None = None


def _compile_keyword(keyword: ProhibitedKeyword):
    if keyword.is_regex:
        try:
            return re.compile(keyword.pattern, re.IGNORECASE)
        except re.error:
            return None
    return None


def scan_text(text: str, kinds: set[str] | None = None) -> list[TextMatch]:
    text = text or ''
    matches: list[TextMatch] = []

    for keyword in ProhibitedKeyword.objects.filter(is_active=True):
        if kinds and keyword.kind not in kinds:
            continue
        regex = _compile_keyword(keyword)
        if regex is not None:
            found = regex.search(text)
            if found:
                matches.append(
                    TextMatch(
                        kind=keyword.kind,
                        severity=keyword.severity,
                        pattern=keyword.pattern,
                        matched_text=found.group(0)[:300],
                        keyword=keyword,
                    )
                )
        elif keyword.pattern.lower() in text.lower():
            matches.append(
                TextMatch(
                    kind=keyword.kind,
                    severity=keyword.severity,
                    pattern=keyword.pattern,
                    matched_text=keyword.pattern[:300],
                    keyword=keyword,
                )
            )

    if kinds is None or ProhibitedKeyword.Kind.CREDENTIAL in kinds:
        for pattern in CREDENTIAL_PATTERNS:
            found = pattern.search(text)
            if found:
                matches.append(
                    TextMatch(
                        kind=ProhibitedKeyword.Kind.CREDENTIAL,
                        severity=ProhibitedKeyword.Severity.HIGH,
                        pattern='permintaan OTP/password',
                        matched_text=found.group(0)[:300],
                    )
                )
                break

    lowered = text.lower()
    if kinds is None or ProhibitedKeyword.Kind.PAYMENT in kinds:
        if any(word in lowered for word in PAYMENT_WORDS) and (
            BANK_RE.search(text) or PHONE_RE.search(text)
        ):
            matches.append(
                TextMatch(
                    kind=ProhibitedKeyword.Kind.PAYMENT,
                    severity=ProhibitedKeyword.Severity.HIGH,
                    pattern='transaksi di luar platform',
                    matched_text=text[:300],
                )
            )

    if kinds is None or ProhibitedKeyword.Kind.CONTACT in kinds:
        if any(word in lowered for word in CONTACT_WORDS) and (
            PHONE_RE.search(text) or URL_RE.search(text)
        ):
            matches.append(
                TextMatch(
                    kind=ProhibitedKeyword.Kind.CONTACT,
                    severity=ProhibitedKeyword.Severity.MEDIUM,
                    pattern='ajakan pindah kontak',
                    matched_text=text[:300],
                )
            )

    if URL_RE.search(text):
        matches.append(
            TextMatch(
                kind=ProhibitedKeyword.Kind.CONTACT,
                severity=ProhibitedKeyword.Severity.LOW,
                pattern='tautan eksternal',
                matched_text=URL_RE.search(text).group(0)[:300],
            )
        )

    # Deduplikasi berdasarkan kind + potongan teks.
    unique: dict[tuple[str, str], TextMatch] = {}
    for match in matches:
        unique[(match.kind, match.matched_text)] = match
    return list(unique.values())


def should_block_message(matches: list[TextMatch]) -> bool:
    return any(
        match.kind == ProhibitedKeyword.Kind.CREDENTIAL
        and match.severity == ProhibitedKeyword.Severity.HIGH
        for match in matches
    )


def should_block_task(matches: list[TextMatch]) -> bool:
    return any(
        match.kind == ProhibitedKeyword.Kind.ILLEGAL
        and match.severity == ProhibitedKeyword.Severity.HIGH
        for match in matches
    )


def create_flags(
    source_type: str, source_id: int, matches: list[TextMatch]
) -> list[ModerationFlag]:
    flags = [
        ModerationFlag(
            source_type=source_type,
            source_id=source_id,
            keyword=match.keyword,
            pattern=match.pattern[:200],
            matched_text=match.matched_text,
            kind=match.kind,
            severity=match.severity,
        )
        for match in matches
    ]
    if flags:
        return ModerationFlag.objects.bulk_create(flags)
    return []


def report_user(
    *,
    reporter,
    reported_user,
    reason: str,
    note: str = '',
    task=None,
    thread=None,
    message=None,
) -> UserReport:
    if reporter.pk == reported_user.pk:
        raise ValueError('Tidak bisa melaporkan diri sendiri.')
    return UserReport.objects.create(
        reporter=reporter,
        reported_user=reported_user,
        reason=reason,
        note=note,
        task=task,
        thread=thread,
        message=message,
    )


def has_blocked(blocker, blocked) -> bool:
    from accounts.models import UserBlock

    return UserBlock.objects.filter(blocker=blocker, blocked=blocked).exists()


def review_flag(flag: ModerationFlag, reviewer, action: str, status: str) -> ModerationFlag:
    flag.status = status
    flag.reviewed_by = reviewer
    flag.reviewed_at = timezone.now()
    flag.action = action
    flag.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'action'])
    return flag
