from django.db import migrations

STARTING_CREDITS = 100


def create_missing_profiles(apps, schema_editor):
    """Beri saldo awal untuk user yang sudah ada sebelum fitur kredit dibuat."""
    User = apps.get_model('auth', 'User')
    Profile = apps.get_model('tasks', 'Profile')

    for user in User.objects.all():
        Profile.objects.get_or_create(user_id=user.pk, defaults={'credits': STARTING_CREDITS})


def remove_profiles(apps, schema_editor):
    # Tidak ada yang perlu dibalik: profile memang bagian dari data user.
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        ('tasks', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(create_missing_profiles, remove_profiles),
    ]
