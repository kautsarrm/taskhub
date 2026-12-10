from __future__ import annotations

import pytest
from django.urls import reverse

from tasks.models import Task
from tasks.services import cancel_task, publish_task, report_task


pytestmark = pytest.mark.django_db


def make_task(creator, category, area, **overrides):
    data = {
        'creator': creator,
        'category': category,
        'area': area,
        'title': 'Antar paket ke kantor pos',
        'public_description': 'Ambil paket dan antar ke kantor pos terdekat.',
        'budget': 50_000,
        'status': Task.Status.PUBLISHED,
    }
    data.update(overrides)
    return Task.objects.create(**data)


def task_payload(category, area, **overrides):
    data = {
        'title': 'Antar paket ke kantor pos',
        'category': category.pk,
        'area': area.pk,
        'budget': 50_000,
        'location_hint': 'Dekat stasiun MRT',
        'public_description': 'Ambil paket dan antar ke kantor pos terdekat.',
        'private_instructions': 'Nama penerima: Budi. Hubungi lewat chat.',
        'location_detail': 'Jl. Rahasia No. 5, unit 3A',
        'action': 'publish',
    }
    data.update(overrides)
    return data


def test_owner_can_publish_task_and_private_fields_are_encrypted(
    client, make_user, category, area
):
    owner = make_user(level=1)
    client.force_login(owner)

    response = client.post(
        reverse('tasks:create'), task_payload(category, area)
    )

    assert response.status_code == 302
    task = Task.objects.get(title='Antar paket ke kantor pos')
    assert task.status == Task.Status.PUBLISHED
    assert task.private_instructions.startswith('Nama penerima')
    assert 'Jl. Rahasia' not in task.location_enc
    assert task.location_detail == 'Jl. Rahasia No. 5, unit 3A'


def test_private_fields_are_hidden_from_non_owner(
    client, make_user, category, area
):
    owner = make_user(level=1)
    viewer = make_user(level=1)
    task = make_task(owner, category, area)
    task.set_private_instructions('Instruksi sangat rahasia')
    task.set_location_detail('Alamat sangat rahasia')
    task.save()

    client.force_login(viewer)
    response = client.get(reverse('tasks:detail', args=[task.pk]))
    body = response.content.decode()

    assert response.status_code == 200
    assert 'Instruksi sangat rahasia' not in body
    assert 'Alamat sangat rahasia' not in body


def test_owner_sees_private_fields(client, make_user, category, area):
    owner = make_user(level=1)
    task = make_task(owner, category, area)
    task.set_private_instructions('Instruksi sangat rahasia')
    task.set_location_detail('Alamat sangat rahasia')
    task.save()

    client.force_login(owner)
    response = client.get(reverse('tasks:detail', args=[task.pk]))

    body = response.content.decode()
    assert 'Instruksi sangat rahasia' in body
    assert 'Alamat sangat rahasia' in body


def test_draft_is_not_public_but_owner_can_see_it(client, make_user, category, area):
    owner = make_user(level=1)
    draft = make_task(
        owner, category, area, title='Draft rahasia', status=Task.Status.DRAFT
    )

    response = client.get(reverse('tasks:list'))
    assert 'Draft rahasia' not in response.content.decode()

    client.force_login(owner)
    response = client.get(reverse('tasks:detail', args=[draft.pk]))
    assert response.status_code == 200


def test_other_user_cannot_edit_task(client, make_user, category, area):
    owner = make_user(level=1)
    other = make_user(level=1)
    task = make_task(owner, category, area, status=Task.Status.DRAFT)

    client.force_login(other)
    response = client.get(reverse('tasks:edit', args=[task.pk]))
    assert response.status_code == 404


def test_level_zero_cannot_create_task(client, make_user):
    user = make_user(level=0)
    client.force_login(user)

    response = client.get(reverse('tasks:create'))

    assert response.status_code == 302
    assert response.url == reverse('accounts:verify_phone')


def test_budget_above_level_limit_is_rejected(
    client, make_user, category, area
):
    owner = make_user(level=1)
    client.force_login(owner)

    response = client.post(
        reverse('tasks:create'),
        task_payload(category, area, budget=200_000),
    )

    assert response.status_code == 200
    assert Task.objects.count() == 0
    assert 'Batas nilai task level kamu' in response.content.decode()


def test_illegal_keyword_blocks_publish(
    client, make_user, category, area, illegal_keyword
):
    owner = make_user(level=1)
    client.force_login(owner)

    response = client.post(
        reverse('tasks:create'),
        task_payload(category, area, title='Jual sabu murah'),
    )

    assert response.status_code == 302
    task = Task.objects.get(title='Jual sabu murah')
    assert task.status == Task.Status.DRAFT


def test_report_threshold_hides_task(client, make_user, category, area):
    owner = make_user(level=1)
    task = make_task(owner, category, area)
    reporters = [make_user(level=1) for _ in range(3)]

    for reporter in reporters:
        report_task(task, reporter, 'spam', 'Laporan uji')

    task.refresh_from_db()
    assert task.report_count == 3
    assert task.is_hidden is True
    assert task.hidden_until is not None
    assert task not in Task.objects.public()


def test_only_creator_can_cancel(client, make_user, category, area):
    owner = make_user(level=1)
    other = make_user(level=1)
    task = make_task(owner, category, area)

    with pytest.raises(Exception):
        cancel_task(task, other)

    cancel_task(task, owner)
    task.refresh_from_db()
    assert task.status == Task.Status.CANCELLED


def test_publish_requires_owner(make_user, category, area):
    owner = make_user(level=1)
    other = make_user(level=1)
    task = make_task(owner, category, area, status=Task.Status.DRAFT)

    with pytest.raises(Exception):
        publish_task(task, other)
