from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models


class Supplier(models.Model):
    name = models.CharField(max_length=200, unique=True, verbose_name='Поставщик (Склад)')

    class Meta:
        ordering = ('name',)
        verbose_name = 'Поставщик'
        verbose_name_plural = 'Поставщики'

    def __str__(self):
        return self.name


class Part(models.Model):
    article = models.CharField(max_length=100, verbose_name='Артикул', db_index=True)
    brand = models.CharField(max_length=100, verbose_name='Бренд', db_index=True)

    class Meta:
        ordering = ('brand', 'article')
        constraints = [
            models.UniqueConstraint(fields=['article', 'brand'], name='unique_part_article_brand'),
        ]
        verbose_name = 'Запчасть'
        verbose_name_plural = 'Запчасти'

    def __str__(self):
        return f'{self.brand} {self.article}'


class Stock(models.Model):
    part = models.ForeignKey(Part, on_delete=models.CASCADE, verbose_name='Товар')
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, verbose_name='Поставщик')
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name='Цена',
    )
    quantity = models.PositiveIntegerField(
        verbose_name='Количество',
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    date = models.DateField(verbose_name='Дата обновления', null=True, blank=True)
    is_sale = models.BooleanField(default=False, verbose_name='Распродажа')

    class Meta:
        ordering = ('part__brand', 'part__article', 'supplier__name')
        constraints = [
            models.UniqueConstraint(fields=['part', 'supplier'], name='unique_stock_part_supplier'),
        ]
        verbose_name = 'Остаток'
        verbose_name_plural = 'Остатки'

    def __str__(self):
        return f'{self.part} - {self.supplier}'


class SaleStock(Stock):
    class Meta:
        proxy = True
        verbose_name = 'Распродажа'
        verbose_name_plural = 'Распродажа'


class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='cart')
    note = models.TextField(blank=True, verbose_name='Заметка')

    class Meta:
        verbose_name = 'Корзина'
        verbose_name_plural = 'Корзины'

    def __str__(self):
        return f'Корзина {self.user.username}'


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    stock = models.ForeignKey(Stock, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['cart', 'stock'], name='unique_cart_stock'),
        ]
        verbose_name = 'Позиция корзины'
        verbose_name_plural = 'Позиции корзины'

    def __str__(self):
        return f'{self.stock.part.article} x {self.quantity}'


class Order(models.Model):
    class Status(models.TextChoices):
        PROCESSING = 'processing', 'В сборке'
        ASSEMBLED = 'assembled', 'Собран'
        SHIPPED = 'shipped', 'Отправлен'

    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='Пользователь')
    total_items = models.PositiveIntegerField(default=0, verbose_name='Общее количество')
    total_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        verbose_name='Общая сумма',
    )
    note = models.TextField(blank=True, verbose_name='Заметка')
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PROCESSING,
        verbose_name='Статус',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Дата создания')

    class Meta:
        ordering = ('-created_at',)
        verbose_name = 'Заказ'
        verbose_name_plural = 'Заказы'

    def __str__(self):
        return f'Заказ #{self.id}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    stock = models.ForeignKey(Stock, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)], verbose_name='Заказано')
    assembled_quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(0)],
        verbose_name='Собрано',
        null=True,
        blank=True,
    )
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='Цена')

    class Meta:
        verbose_name = 'Позиция заказа'
        verbose_name_plural = 'Позиции заказа'

    def __str__(self):
        return f'{self.stock.part.article} x {self.quantity}'

    @property
    def subtotal(self):
        return self.price * self.effective_quantity

    @property
    def effective_quantity(self):
        if self.assembled_quantity is not None:
            return self.assembled_quantity
        return self.quantity
