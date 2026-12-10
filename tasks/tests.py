import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import Conversation, Message, Profile, Task

User = get_user_model()


class HealthCheckTests(TestCase):
    def test_health_endpoint(self):
        response = self.client.get('/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})
        self.assertEqual(self.client.get('/health/').status_code, 200)


class EnsureSuperuserTests(TestCase):
    def test_creates_superuser_from_env(self):
        env = {
            'DJANGO_SUPERUSER_USERNAME': 'admin',
            'DJANGO_SUPERUSER_EMAIL': 'admin@example.com',
            'DJANGO_SUPERUSER_PASSWORD': 'rahasia-admin-123',
        }
        with patch.dict(os.environ, env):
            call_command('ensure_superuser', stdout=StringIO())

        user = User.objects.get(username='admin')
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertEqual(user.email, 'admin@example.com')
        self.assertTrue(user.check_password('rahasia-admin-123'))

    def test_skips_when_env_missing(self):
        env = {'DJANGO_SUPERUSER_USERNAME': '', 'DJANGO_SUPERUSER_PASSWORD': ''}
        with patch.dict(os.environ, env):
            call_command('ensure_superuser', stdout=StringIO())

        self.assertFalse(User.objects.filter(is_superuser=True).exists())


class TaskFlowTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', password='rahasia123')
        self.bob = User.objects.create_user('bob', password='rahasia123')
        self.charlie = User.objects.create_user('charlie', password='rahasia123')
        self.client.login(username='alice', password='rahasia123')

    def create_task(self, reward=30_000):
        return self.client.post(
            reverse('task_create'),
            {'title': 'Review desain', 'description': 'Cek tampilan mobile.', 'reward': reward},
        )

    def test_new_user_gets_starting_balance(self):
        self.assertEqual(Profile.objects.get(user=self.alice).balance, 100_000)

    def test_create_task_holds_reward(self):
        response = self.create_task()
        self.assertRedirects(response, reverse('home'))

        task = Task.objects.get(title='Review desain')
        self.assertEqual(task.creator, self.alice)
        self.assertEqual(task.status, Task.Status.OPEN)
        self.assertEqual(Profile.objects.get(user=self.alice).balance, 70_000)

    def test_cannot_create_task_beyond_balance(self):
        response = self.create_task(reward=500_000)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Task.objects.count(), 0)
        self.assertEqual(Profile.objects.get(user=self.alice).balance, 100_000)

    def test_full_flow_pays_worker_after_approval(self):
        self.create_task()
        task = Task.objects.get(title='Review desain')

        self.client.logout()
        self.client.login(username='bob', password='rahasia123')
        self.client.post(reverse('task_take', args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.worker, self.bob)
        self.assertEqual(task.status, Task.Status.IN_PROGRESS)

        self.client.post(reverse('task_submit', args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.SUBMITTED)
        # Belum ada pembayaran sebelum disetujui.
        self.assertEqual(Profile.objects.get(user=self.bob).balance, 100_000)

        self.client.logout()
        self.client.login(username='alice', password='rahasia123')
        self.client.post(reverse('task_approve', args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.COMPLETED)
        self.assertEqual(Profile.objects.get(user=self.bob).balance, 130_000)

    def test_creator_cannot_take_own_task(self):
        self.create_task()
        task = Task.objects.get(title='Review desain')
        self.client.post(reverse('task_take', args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.OPEN)
        self.assertIsNone(task.worker)

    def test_cancel_open_task_refunds_creator(self):
        self.create_task()
        task = Task.objects.get(title='Review desain')
        self.client.post(reverse('task_cancel', args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.CANCELLED)
        self.assertEqual(Profile.objects.get(user=self.alice).balance, 100_000)

    def test_only_creator_can_approve(self):
        self.create_task()
        task = Task.objects.get(title='Review desain')

        self.client.logout()
        self.client.login(username='bob', password='rahasia123')
        self.client.post(reverse('task_take', args=[task.pk]))
        self.client.post(reverse('task_submit', args=[task.pk]))

        self.client.logout()
        self.client.login(username='charlie', password='rahasia123')
        self.client.post(reverse('task_approve', args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.SUBMITTED)
        self.assertEqual(Profile.objects.get(user=self.bob).balance, 100_000)


class ChatTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', password='rahasia123')
        self.bob = User.objects.create_user('bob', password='rahasia123')
        self.charlie = User.objects.create_user('charlie', password='rahasia123')
        self.task = Task.objects.create(
            creator=self.alice,
            title='Review desain',
            description='Cek tampilan mobile.',
            reward=30_000,
        )

    def test_prospect_opens_chat_and_sends_message(self):
        self.client.login(username='bob', password='rahasia123')
        response = self.client.get(reverse('task_chat', args=[self.task.pk]))

        conversation = Conversation.objects.get(task=self.task, participant=self.bob)
        self.assertRedirects(
            response,
            reverse(
                'conversation_detail',
                kwargs={'task_pk': self.task.pk, 'pk': conversation.pk},
            ),
        )

        response = self.client.post(
            reverse(
                'conversation_detail',
                kwargs={'task_pk': self.task.pk, 'pk': conversation.pk},
            ),
            {'body': 'Halo, apakah reward bisa naik jadi Rp 40.000?'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(conversation.messages.count(), 1)
        self.assertEqual(conversation.messages.first().sender, self.bob)

    def test_creator_sees_inbox_and_replies(self):
        conversation = Conversation.objects.create(task=self.task, participant=self.bob)
        Message.objects.create(
            conversation=conversation,
            sender=self.bob,
            body='Bisa nego reward?',
        )

        self.client.login(username='alice', password='rahasia123')
        response = self.client.get(reverse('inbox'))
        self.assertContains(response, 'Bisa nego reward?')

        response = self.client.post(
            reverse(
                'conversation_detail',
                kwargs={'task_pk': self.task.pk, 'pk': conversation.pk},
            ),
            {'body': 'Boleh, Rp 35.000 ya.'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(conversation.messages.count(), 2)

    def test_third_user_cannot_read_conversation(self):
        conversation = Conversation.objects.create(task=self.task, participant=self.bob)

        self.client.login(username='charlie', password='rahasia123')
        response = self.client.get(
            reverse(
                'conversation_detail',
                kwargs={'task_pk': self.task.pk, 'pk': conversation.pk},
            )
        )
        self.assertEqual(response.status_code, 404)

    def test_cannot_start_chat_after_task_taken_by_someone_else(self):
        self.task.worker = self.charlie
        self.task.status = Task.Status.IN_PROGRESS
        self.task.save()

        self.client.login(username='bob', password='rahasia123')
        response = self.client.get(reverse('task_chat', args=[self.task.pk]))
        self.assertRedirects(response, reverse('home'))
        self.assertFalse(
            Conversation.objects.filter(task=self.task, participant=self.bob).exists()
        )

    def test_chat_closed_after_task_completed(self):
        self.task.worker = self.bob
        self.task.status = Task.Status.COMPLETED
        self.task.save()
        conversation = Conversation.objects.create(task=self.task, participant=self.bob)

        self.client.login(username='bob', password='rahasia123')
        response = self.client.post(
            reverse(
                'conversation_detail',
                kwargs={'task_pk': self.task.pk, 'pk': conversation.pk},
            ),
            {'body': 'Pesan setelah selesai'},
        )
        self.assertRedirects(
            response,
            reverse(
                'conversation_detail',
                kwargs={'task_pk': self.task.pk, 'pk': conversation.pk},
            ),
        )
        self.assertEqual(conversation.messages.count(), 0)

    def test_messages_api_returns_only_new_messages(self):
        conversation = Conversation.objects.create(task=self.task, participant=self.bob)
        old = Message.objects.create(
            conversation=conversation,
            sender=self.bob,
            body='Pesan lama',
        )

        self.client.login(username='alice', password='rahasia123')
        url = reverse(
            'conversation_messages',
            kwargs={'task_pk': self.task.pk, 'pk': conversation.pk},
        )
        response = self.client.get(url, {'after': old.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['messages'], [])

        new = Message.objects.create(
            conversation=conversation,
            sender=self.bob,
            body='Pesan baru',
        )
        response = self.client.get(url, {'after': old.pk})
        self.assertEqual(response.json()['messages'][0]['id'], new.pk)
        self.assertEqual(response.json()['messages'][0]['body'], 'Pesan baru')


class SearchTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', password='rahasia123')
        self.bob = User.objects.create_user('bob', password='rahasia123')
        self.task = Task.objects.create(
            creator=self.alice,
            title='Desain poster promo',
            description='Poster untuk acara kampus.',
            reward=25_000,
        )
        self.client.login(username='bob', password='rahasia123')

    def test_search_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('search'))
        self.assertEqual(response.status_code, 302)

    def test_search_matches_task_title(self):
        response = self.client.get(reverse('search'), {'q': 'poster'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Desain poster promo')
        self.assertEqual(list(response.context['tasks']), [self.task])

    def test_search_matches_task_description(self):
        response = self.client.get(reverse('search'), {'q': 'kampus'})
        self.assertEqual(list(response.context['tasks']), [self.task])

    def test_search_matches_accounts(self):
        response = self.client.get(reverse('search'), {'q': 'alice'})
        self.assertIn(self.alice, list(response.context['accounts']))
        self.assertContains(response, 'alice')

    def test_empty_query_has_no_results(self):
        response = self.client.get(reverse('search'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['tasks']), [])
        self.assertEqual(list(response.context['accounts']), [])

    def test_profile_shows_open_tasks(self):
        response = self.client.get(reverse('profile', args=['alice']))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Desain poster promo')
        self.assertContains(response, '1 terbuka')

    def test_profile_unknown_user_returns_404(self):
        response = self.client.get(reverse('profile', args=['tidak-ada']))
        self.assertEqual(response.status_code, 404)
