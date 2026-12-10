from django.contrib.auth.signals import user_logged_in
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import User, UserProfile
from .services import record_device


@receiver(post_save, sender=User)
def ensure_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(
            user=instance,
            defaults={'display_name': instance.email.split('@')[0][:60]},
        )


@receiver(user_logged_in)
def remember_device(sender, request, user, **kwargs):
    try:
        record_device(user, request)
    except Exception:  # noqa: BLE001
        # Jangan sampai login gagal hanya karena pencatatan perangkat.
        import logging

        logging.getLogger(__name__).exception('Gagal mencatat perangkat')
