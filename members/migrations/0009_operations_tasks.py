from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


STARTER_TASKS = [
    (
        'Review pending earner applications',
        'Check each new earner profile and confirm the joining payment before approving access.',
        'high',
    ),
    (
        'Reconcile pending PayHero joining payments',
        'Review payments still awaiting confirmation and resolve any unmatched M-Pesa receipts.',
        'high',
    ),
    (
        'Assign paid service bookings',
        'Match paid chat and Kiswahili bookings with an approved earner who offers that service.',
        'high',
    ),
    (
        'Send due earner payouts',
        'Send due payouts using the earner’s selected method, then record the transfer reference.',
        'high',
    ),
    (
        'Review open member safety reports',
        'Investigate open chat reports and update each report after review.',
        'urgent',
    ),
    (
        'Check the signup and payment journey',
        'Periodically confirm that customer signup, earner signup, and the joining-fee STK flow work.',
        'normal',
    ),
]


def add_starter_tasks(apps, schema_editor):
    OperationsTask = apps.get_model('members', 'OperationsTask')
    for title, description, priority in STARTER_TASKS:
        OperationsTask.objects.get_or_create(
            title=title,
            defaults={'description': description, 'priority': priority, 'status': 'todo'},
        )


def remove_starter_tasks(apps, schema_editor):
    OperationsTask = apps.get_model('members', 'OperationsTask')
    OperationsTask.objects.filter(title__in=[task[0] for task in STARTER_TASKS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('members', '0008_providerpayout_amount_kes_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='OperationsTask',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=200)),
                ('description', models.TextField(blank=True)),
                ('status', models.CharField(choices=[('todo', 'To do'), ('in_progress', 'In progress'), ('done', 'Done')], default='todo', max_length=20)),
                ('priority', models.CharField(choices=[('low', 'Low'), ('normal', 'Normal'), ('high', 'High'), ('urgent', 'Urgent')], default='normal', max_length=20)),
                ('due_date', models.DateField(blank=True, null=True)),
                ('completed_at', models.DateTimeField(blank=True, editable=False, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('assigned_to', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='heartconnect_operations_tasks', to=settings.AUTH_USER_MODEL)),
                ('created_by', models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='heartconnect_tasks_created', to=settings.AUTH_USER_MODEL)),
                ('related_booking', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='operations_tasks', to='members.servicebooking')),
                ('related_member', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='operations_tasks', to='members.applicant')),
            ],
            options={
                'verbose_name': 'operations task',
                'verbose_name_plural': 'operations tasks',
                'ordering': ['status', 'due_date', '-created_at'],
            },
        ),
        migrations.RunPython(add_starter_tasks, remove_starter_tasks),
    ]
