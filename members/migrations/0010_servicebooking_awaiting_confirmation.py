from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('members', '0009_operations_tasks'),
    ]

    operations = [
        migrations.AlterField(
            model_name='servicebooking',
            name='status',
            field=models.CharField(
                choices=[
                    ('awaiting_payment', 'Awaiting payment'),
                    ('awaiting_confirmation', 'Paid, pending confirmation'),
                    ('awaiting_assignment', 'Confirmed, awaiting assignment'),
                    ('assigned', 'Assigned'),
                    ('completed', 'Completed'),
                    ('cancelled', 'Cancelled'),
                ],
                default='awaiting_payment',
                max_length=30,
            ),
        ),
    ]
