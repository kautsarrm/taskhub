from __future__ import annotations

import json
import logging

from core.crypto import hash_value
from core.ratelimit import client_ip

from .models import AuditLog

logger = logging.getLogger(__name__)


def _jsonable(value):
    if value is None:
        return None
    try:
        json.dumps(value)
        return value
    except TypeError:
        return {'repr': repr(value)}


def log_action(
    *,
    actor=None,
    action: str,
    obj=None,
    object_type: str = '',
    object_id: str = '',
    before=None,
    after=None,
    reason: str = '',
    request=None,
) -> AuditLog:
    if obj is not None:
        object_type = obj._meta.label_lower
        object_id = str(obj.pk)
    ip_hash = ''
    request_id = ''
    if request is not None:
        ip_hash = hash_value(client_ip(request), 'ip')
        request_id = request.META.get('HTTP_X_REQUEST_ID', '')[:64]
    return AuditLog.objects.create(
        actor=actor,
        actor_role=getattr(actor, 'role', '') or '',
        action=action,
        object_type=object_type,
        object_id=object_id,
        before=_jsonable(before),
        after=_jsonable(after),
        reason=reason,
        ip_hash=ip_hash,
        request_id=request_id,
    )
