from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Profile, Task

User = get_user_model()


class TaskFlowTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', password='rahasia123')
        self.bob = User.objects.create_user('bob', password='rahasia123')
        self.charlie = User.objects.create_user('charlie', password='rahasia123')
        self.client.login(username='alice', password='rahasia123')

    def create_task(self, reward=30):
        return self.client.post(
            reverse('task_create'),
            {'title': 'Review desain', 'description': 'Cek tampilan mobile.', 'reward': reward},
        )

    def test_new_user_gets_starting_credits(self):
        self.assertEqual(Profile.objects.get(user=self.alice).credits, 100)

    def test_create_task_holds_reward(self):
        response = self.create_task()
        self.assertRedirects(response, reverse('home'))

        task = Task.objects.get(title='Review desain')
        self.assertEqual(task.creator, self.alice)
        self.assertEqual(task.status, Task.Status.OPEN)
        self.assertEqual(Profile.objects.get(user=self.alice).credits, 70)

    def test_cannot_create_task_beyond_balance(self):
        response = self.create_task(reward=500)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Task.objects.count(), 0)
        self.assertEqual(Profile.objects.get(user=self.alice).credits, 100)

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
        self.assertEqual(Profile.objects.get(user=self.bob).credits, 100)

        self.client.logout()
        self.client.login(username='alice', password='rahasia123')
        self.client.post(reverse('task_approve', args=[task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.COMPLETED)
        self.assertEqual(Profile.objects.get(user=self.bob).credits, 130)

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
        self.assertEqual(Profile.objects.get(user=self.alice).credits, 100)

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
        self.assertEqual(Profile.objects.get(user=self.bob).credits, 100)
