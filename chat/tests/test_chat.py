from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from accounts.models import UserBlock
from audit.models import AuditLog
from chat.models import ChatAccessLog, ChatMessage, ChatThread
from chat.services import post_message, start_thread
from tasks.models import Task


pytestmark = pytest.mark.django_db


@pytest.fixture
def task(make_user, category, area):
    owner = make_user(level=1)
    task = Task.objects.create(
        creator=owner,
        category=category,
        area=area,
        title='Antar dokumen',
        public_description='Antar dokumen ke kantor.',
        budget=30_000,
        status=Task.Status.PUBLISHED,
    )
    return task


@pytest.fixture
def thread(task, make_user):
    worker = make_user(level=1)
    thread = start_thread(task, worker)
    return thread


def test_start_thread_changes_task_to_negotiating(task, make_user):
    worker = make_user(level=1)
    thread = start_thread(task, worker)

    task.refresh_from_db()
    assert thread.owner_id == task.creator_id
    assert thread.initiator_id == worker.pk
    assert task.status == Task.Status.NEGOTIATING
    assert thread.participants.count() == 2


def test_start_thread_from_view(client, task, make_user):
    worker = make_user(level=1)
    client.force_login(worker)

    response = client.post(reverse('chat:start', args=[task.pk]))

    assert response.status_code == 302
    thread = ChatThread.objects.get(task=task, initiator=worker)
    assert response.url == reverse('chat:detail', args=[thread.pk])


def test_creator_cannot_start_thread_on_own_task(task):
    with pytest.raises(ValidationError):
        start_thread(task, task.creator)


def test_message_is_encrypted_at_rest(thread, make_user):
    worker = thread.initiator
    message = post_message(thread, worker, 'Halo, dokumennya sudah siap?')

    assert message.body == 'Halo, dokumennya sudah siap?'
    assert 'dokumennya' not in message.body_enc
    assert ChatMessage.objects.get(pk=message.pk).body == 'Halo, dokumennya sudah siap?'


def test_non_participant_cannot_open_thread(client, thread, make_user):
    outsider = make_user(level=1)
    client.force_login(outsider)

    response = client.get(reverse('chat:detail', args=[thread.pk]))

    assert response.status_code == 404


def test_credential_request_is_blocked_and_audited(thread):
    worker = thread.initiator

    with pytest.raises(ValidationError):
        post_message(thread, worker, 'Kirim OTP 123456 kamu sekarang')

    assert ChatMessage.objects.count() == 0
    assert AuditLog.objects.filter(
        action='chat.block_credential_request'
    ).exists()


def test_blocked_user_cannot_send_message(thread):
    worker = thread.initiator
    owner = thread.owner
    UserBlock.objects.create(blocker=worker, blocked=owner)

    with pytest.raises(ValidationError):
        post_message(thread, worker, 'Halo')
    with pytest.raises(ValidationError):
        post_message(thread, owner, 'Halo')


def test_staff_access_is_logged(client, thread, make_user):
    staff = make_user(level=1, is_staff=True)
    client.force_login(staff)

    response = client.get(
        reverse('chat:detail', args=[thread.pk]),
        {'reason': 'Tinjau laporan pengguna'},
    )

    assert response.status_code == 200
    assert ChatAccessLog.objects.filter(
        thread=thread, actor=staff, reason='Tinjau laporan pengguna'
    ).exists()
    assert AuditLog.objects.filter(action='chat.staff_access').exists()


def test_message_html_is_escaped(client, thread):
    worker = thread.initiator
    post_message(thread, worker, '<script>alert(1)</script> halo')
    client.force_login(worker)

    response = client.get(reverse('chat:detail', args=[thread.pk]))
    body = response.content.decode()

    assert '<script>alert(1)</script>' not in body
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in body
