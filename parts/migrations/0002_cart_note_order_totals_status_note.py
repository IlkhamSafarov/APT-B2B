from decimal import Decimal

from django.db import migrations, models


def fill_order_totals(apps, schema_editor):
    Order = apps.get_model('parts', 'Order')
    for order in Order.objects.all():
        total_items = 0
        total_price = Decimal('0.00')
        for item in order.items.all():
            total_items += item.quantity
            total_price += item.price * item.quantity
        order.total_items = total_items
        order.total_price = total_price
        order.save(update_fields=['total_items', 'total_price'])


class Migration(migrations.Migration):

    dependencies = [
        ('parts', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='cart',
            name='note',
            field=models.TextField(blank=True, verbose_name='Заметка'),
        ),
        migrations.AddField(
            model_name='order',
            name='note',
            field=models.TextField(blank=True, verbose_name='Заметка'),
        ),
        migrations.AddField(
            model_name='order',
            name='status',
            field=models.CharField(choices=[('processing', 'В сборке'), ('assembled', 'Собран'), ('shipped', 'Отправлен')], default='processing', max_length=20, verbose_name='Статус'),
        ),
        migrations.AddField(
            model_name='order',
            name='total_items',
            field=models.PositiveIntegerField(default=0, verbose_name='Общее количество'),
        ),
        migrations.AddField(
            model_name='order',
            name='total_price',
            field=models.DecimalField(decimal_places=2, default=0, max_digits=12, verbose_name='Общая сумма'),
        ),
        migrations.RunPython(fill_order_totals, migrations.RunPython.noop),
    ]
