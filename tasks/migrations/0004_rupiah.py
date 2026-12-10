import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

RATE = 1000


def credits_to_rupiah(apps, schema_editor):
    """Konversi data lama: 1 kredit = Rp 1.000."""
    Profile = apps.get_model('tasks', 'Profile')
    Task = apps.get_model('tasks', 'Task')
    BalanceTransaction = apps.get_model('tasks', 'BalanceTransaction')

    Profile.objects.update(balance=models.F('balance') * RATE)
    Task.objects.update(reward=models.F('reward') * RATE)
    BalanceTransaction.objects.update(amount=models.F('amount') * RATE)


class Migration(migrations.Migration):

    dependencies = [
        ('tasks', '0003_conversation_message_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameField(
            model_name='profile',
            old_name='credits',
            new_name='balance',
        ),
        migrations.RenameModel(
            old_name='CreditTransaction',
            new_name='BalanceTransaction',
        ),
        migrations.RunPython(credits_to_rupiah, migrations.RunPython.noop),
        migrations.AlterModelOptions(
            name='balancetransaction',
            options={
                'ordering': ['-created_at'],
                'verbose_name': 'Transaksi Saldo',
                'verbose_name_plural': 'Transaksi Saldo',
            },
        ),
        migrations.AlterField(
            model_name='profile',
            name='balance',
            field=models.PositiveIntegerField(
                default=100000,
                verbose_name='Saldo (Rp)',
            ),
        ),
        migrations.AlterField(
            model_name='task',
            name='reward',
            field=models.PositiveIntegerField(
                help_text='Jumlah rupiah (Rp) yang diterima pengerja tugas.',
                validators=[django.core.validators.MinValueValidator(1)],
                verbose_name='Reward (Rp)',
            ),
        ),
        migrations.AlterField(
            model_name='balancetransaction',
            name='amount',
            field=models.IntegerField(verbose_name='Nominal (Rp)'),
        ),
        migrations.AlterField(
            model_name='balancetransaction',
            name='task',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='balance_transactions',
                to='tasks.task',
            ),
        ),
        migrations.AlterField(
            model_name='balancetransaction',
            name='user',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='balance_transactions',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
