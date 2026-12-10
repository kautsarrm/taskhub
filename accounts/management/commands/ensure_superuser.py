"""Membuat atau memperbarui superuser dari environment variable.

Dipakai pada platform deploy tanpa shell interaktif (misalnya Render).
Aman dijalankan berulang kali dan tidak melakukan apa pun bila kredensial
belum diisi.
"""

from __future__ import annotations

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Buat/perbarui superuser dari DJANGO_SUPERUSER_EMAIL/PASSWORD.'

    def handle(self, *args, **options):
        email = (
            os.getenv('DJANGO_SUPERUSER_EMAIL')
            or os.getenv('DJANGO_SUPERUSER_USERNAME')
            or ''
        ).strip().lower()
        password = os.getenv('DJANGO_SUPERUSER_PASSWORD') or ''

        if not email or not password:
            self.stdout.write(
                'DJANGO_SUPERUSER_EMAIL/PASSWORD belum diisi, dilewati.'
            )
            return

        User = get_user_model()
        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                'is_staff': True,
                'is_superuser': True,
                'role': User.Role.SUPERADMIN,
                'status': User.Status.ACTIVE,
                'email_verified': True,
                'phone_verified': True,
                'verification_level': 3,
            },
        )
        user.is_staff = True
        user.is_superuser = True
        user.role = User.Role.SUPERADMIN
        user.status = User.Status.ACTIVE
        user.email_verified = True
        user.set_password(password)
        user.save()

        status = 'dibuat' if created else 'diperbarui'
        self.stdout.write(self.style.SUCCESS(f'Superuser {status}: {email}'))
