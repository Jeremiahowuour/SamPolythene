from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0004_product_parent'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='category',
            name='parent',
        ),
        migrations.RemoveField(
            model_name='product',
            name='parent',
        ),
    ]
