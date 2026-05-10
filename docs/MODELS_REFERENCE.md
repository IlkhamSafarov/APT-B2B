# Справочник моделей

## Supplier

- `name` — уникальное имя поставщика/склада
- `__str__` возвращает `name`
- Используется для группировки остатков по складам.

## Part

- `article` — артикул
- `brand` — бренд
- Уникальность по паре `(article, brand)`
- `__str__` возвращает `'{brand} {article}'`

## Stock

- `part` — FK на `Part`
- `supplier` — FK на `Supplier`
- `price` — цена позиции (nullable)
- `quantity` — количество на складе (nullable)
- `date` — дата обновления
- `is_sale` — флаг распродажи
- `__str__` возвращает `'{part} - {supplier}'`

## SaleStock

- proxy-модель над `Stock`
- отображает распродажные элементы в админке

## Cart

- `user` — `OneToOneField(User)`
- `note` — пользовательская примечание к заказу
- `__str__` возвращает `Корзина {username}`

## CartItem

- `cart` — FK на `Cart`
- `stock` — FK на `Stock`
- `quantity` — число штук в корзине
- `__str__` возвращает `'{article} x {quantity}'`

## Order

- `user` — FK на `User`
- `total_items` — общее количество позиций
- `total_price` — итоговая сумма
- `note` — заметка заказа
- `status` — статус заказа (`processing`, `assembled`, `shipped`)
- `created_at` — дата создания
- `__str__` возвращает `Заказ #{id}`

## OrderItem

- `order` — FK на `Order`
- `stock` — FK на `Stock`, `on_delete=models.PROTECT`
- `quantity` — заказанное количество
- `assembled_quantity` — фактически собранное количество
- `price` — цена за единицу
- `effective_quantity` — свойство, возвращает `assembled_quantity`, если есть, иначе `quantity`
- `subtotal` — свойство, рассчитывающее `price * effective_quantity`
- `__str__` возвращает `'{article} x {quantity}'`

## Примечания по моделям

- `CartItem` имеет уникальность `cart + stock`.
- `OrderItem` сохраняет цену на момент заказа, чтобы история не ломалась при изменении `Stock.price`.
- `SaleStock` не создает новую таблицу, работает через proxy.
