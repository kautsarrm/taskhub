import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    """Buat/perbarui superuser dari environment variable.

    Berguna di platform yang tidak menyediakan shell interaktif
    (misalnya Render free tier). Command ini aman dijalankan berulang kali.
    """

    help = 'Buat superuser dari DJANGO_SUPERUSER_USERNAME/PASSWORD/EMAIL.'

    def handle(self, *args, **options):
        username = (os.getenv('DJANGO_SUPERUSER_USERNAME') or '').strip()
        password = os.getenv('DJANGO_SUPERUSER_PASSWORD') or ''
        email = (os.getenv('DJANGO_SUPERUSER_EMAIL') or '').strip()

        if not username or not password:
            self.stdout.write(
                'DJANGO_SUPERUSER_USERNAME/PASSWORD tidak diisi, dilewati.'
            )
            return

        User = get_user_model()
        user, created = User.objects.get_or_create(
            username=username,
            defaults={'email': email},
        )
        user.email = email or user.email
        user.is_staff = True
        user.is_superuser = True
        user.set_password(password)
        user.save()

        status = 'dibuat' if created else 'diperbarui'
        self.stdout.write(self.style.SUCCESS(f'Superuser {status}: {username}'))
