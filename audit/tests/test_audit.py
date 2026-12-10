from __future__ import annotations

import pytest

from audit.models import AuditLog
from audit.services import log_action


pytestmark = pytest.mark.django_db


def test_audit_log_is_append_only(make_user):
    user = make_user()

    entry = log_action(actor=user, action='test.action', reason='awal')
    assert AuditLog.objects.filter(pk=entry.pk).exists()

    entry.reason = 'diubah'
    with pytest.raises(ValueError):
        entry.save()

    with pytest.raises(ValueError):
        entry.delete()
