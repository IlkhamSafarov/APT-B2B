# Схема базы данных

## Сущности и связи

### Part
- `id` — PK
- `article` — артикул, индекс, `CharField(max_length=100)`
- `brand` — бренд, индекс, `CharField(max_length=100)`
- Уникальное ограничение: `(article, brand)`

### Supplier
- `id` — PK
- `name` — имя склада/поставщика, `CharField(max_length=200)`, уникально

### Stock
- `id` — PK
- `part_id` — FK на `Part`
- `supplier_id` — FK на `Supplier`
- `price` — `DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)`
- `quantity` — `PositiveIntegerField(null=True, blank=True)`
- `date` — `DateField(null=True, blank=True)`
- `is_sale` — `BooleanField(default=False)`
- Уникальное ограничение: `(part, supplier)`

### Cart
- `id` — PK
- `user_id` — `OneToOneField(User, related_name='cart')`
- `note` — `TextField(blank=True)`

### CartItem
- `id` — PK
- `cart_id` — FK на `Cart`
- `stock_id` — FK на `Stock`
- `quantity` — `PositiveIntegerField(default=1)`
- Уникальное ограничение: `(cart, stock)`

### Order
- `id` — PK
- `user_id` — FK на `User`
- `total_items` — `PositiveIntegerField(default=0)`
- `total_price` — `DecimalField(max_digits=12, decimal_places=2, default=0)`
- `note` — `TextField(blank=True)`
- `status` — `CharField(max_length=20)`
- `created_at` — `DateTimeField(auto_now_add=True)`

### OrderItem
- `id` — PK
- `order_id` — FK на `Order` (`related_name='items'`)
- `stock_id` — FK на `Stock` с `on_delete=models.PROTECT`
- `quantity` — `PositiveIntegerField`
- `assembled_quantity` — `PositiveIntegerField(null=True, blank=True)`
- `price` — `DecimalField(max_digits=10, decimal_places=2)`

## Ключевые связи

- `Part` 1:N `Stock`
- `Supplier` 1:N `Stock`
- `Stock` 1:N `CartItem`
- `Cart` 1:N `CartItem`
- `User` 1:1 `Cart`
- `User` 1:N `Order`
- `Order` 1:N `OrderItem`
- `Stock` 1:N `OrderItem`

## Индексы и оптимизация

- `Part.article` и `Part.brand` индексированы.
- `Stock` queryset обычно загружает `part` и `supplier` через `select_related`.
- `Order` и `OrderItem` предзагружаются через `prefetch_related` и `select_related`.

## Особенности целостности

- `OrderItem.stock` защищен от удаления для сохранения истории заказов.
- `CartItem` удаляется при удалении корзины.
- `Stock.quantity` может быть `null`, что означает отсутствие ограничения на количество.
