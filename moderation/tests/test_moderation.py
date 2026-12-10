from __future__ import annotations

import pytest
from django.urls import reverse

from accounts.models import User
from catalog.models import ProhibitedKeyword
from moderation.models import ModerationFlag
from moderation.services import (
    create_flags,
    scan_text,
    should_block_message,
    should_block_task,
)


pytestmark = pytest.mark.django_db


def test_illegal_keyword_blocks_task(illegal_keyword):
    matches = scan_text('Jual sabu murah', kinds={'illegal'})
    assert matches
    assert should_block_task(matches) is True


def test_credential_request_blocks_chat_message():
    matches = scan_text(
        'Tolong kirim OTP 123456 kamu ke saya ya',
        kinds={'credential'},
    )
    assert matches
    assert should_block_message(matches) is True


def test_payment_with_phone_number_is_flagged():
    matches = scan_text(
        'Transfer langsung ke rekening saya 081234567890',
        kinds={'payment'},
    )
    kinds = {match.kind for match in matches}
    assert ProhibitedKeyword.Kind.PAYMENT in kinds


def test_create_flags_persists_matches(illegal_keyword):
    matches = scan_text('Ada sabu', kinds={'illegal'})
    flags = create_flags(ModerationFlag.SourceType.TASK, 42, matches)
    assert len(flags) == 1
    assert flags[0].keyword == illegal_keyword
    assert flags[0].status == ModerationFlag.Status.OPEN


def test_report_user_cannot_report_self(make_user):
    from moderation.services import report_user

    user = make_user()
    with pytest.raises(ValueError):
        report_user(
            reporter=user,
            reported_user=user,
            reason='other',
        )
