from django.db import migrations
from django.utils import timezone


SAMPLE_TASKS = [
    (
        '[SAMPLE] Review an earner profile',
        'Example only: review the submitted profile and verify the joining payment before approving the earner.',
        'todo',
        'high',
    ),
    (
        '[SAMPLE] Match a paid chat booking',
        'Example only: check the confirmed booking, find an approved earner who offers paid chat, then assign the booking.',
        'in_progress',
        'high',
    ),
    (
        '[SAMPLE] Reconcile a PayHero payment',
        'Example only: compare the M-Pesa receipt with PayHero and update the payment record if it matches.',
        'todo',
        'urgent',
    ),
    (
        '[SAMPLE] Send an earner payout',
        'Example only: send the payout using the earner’s saved method and record the transfer reference.',
        'todo',
        'normal',
    ),
    (
        '[SAMPLE] Check the booking confirmation email',
        'Example only: confirm the customer receives an email after a paid booking is confirmed and assigned.',
        'done',
        'low',
    ),
]


def add_sample_tasks(apps, schema_editor):
    OperationsTask = apps.get_model('members', 'OperationsTask')
    for title, description, status, priority in SAMPLE_TASKS:
        completed_at = timezone.now() if status == 'done' else None
        OperationsTask.objects.get_or_create(
            title=title,
            defaults={
                'description': description,
                'status': status,
                'priority': priority,
                'completed_at': completed_at,
            },
        )


def remove_sample_tasks(apps, schema_editor):
    OperationsTask = apps.get_model('members', 'OperationsTask')
    OperationsTask.objects.filter(title__in=[task[0] for task in SAMPLE_TASKS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('members', '0010_servicebooking_awaiting_confirmation'),
    ]

    operations = [
        migrations.RunPython(add_sample_tasks, remove_sample_tasks),
    ]
