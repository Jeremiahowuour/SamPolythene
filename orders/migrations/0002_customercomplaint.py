import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='CustomerComplaint',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('message', models.TextField(max_length=2000)),
                ('status', models.CharField(
                    choices=[
                        ('OPEN', 'Open'),
                        ('IN_PROGRESS', 'In progress'),
                        ('RESOLVED', 'Resolved'),
                    ],
                    default='OPEN',
                    max_length=20,
                )),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('resolved_at', models.DateTimeField(blank=True, null=True)),
                ('master_order', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='complaints',
                    to='orders.masterorder',
                )),
            ],
            options={
                'ordering': ['status', 'created_at'],
            },
        ),
    ]
