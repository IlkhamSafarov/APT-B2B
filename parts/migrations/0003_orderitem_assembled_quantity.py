from django.db import migrations, models
import django.core.validators


def fill_assembled_quantity(apps, schema_editor):
    OrderItem = apps.get_model('parts', 'OrderItem')
    for item in OrderItem.objects.all():
        item.assembled_quantity = item.quantity
        item.save(update_fields=['assembled_quantity'])


class Migration(migrations.Migration):

    dependencies = [
        ('parts', '0002_cart_note_order_totals_status_note'),
    ]

    operations = [
        migrations.AddField(
            model_name='orderitem',
            name='assembled_quantity',
            field=models.PositiveIntegerField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(0)], verbose_name='Собрано'),
        ),
        migrations.RunPython(fill_assembled_quantity, migrations.RunPython.noop),
    ]
