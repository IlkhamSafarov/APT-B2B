# APT Auto Parts B2B: Техническая документация проекта

## TL;DR

Это Django-проект для внутренней B2B-платформы автозапчастей. Основной функционал:

- импорт и экспорт остатков через Django Admin;
- поиск запчастей по артикулу и бренду;
- работа с корзиной пользователя;
- оформление заказа и списание остатков со склада;
- экспорт корзины и заказа в XLSX.

Ключевые сущности:

- `Part` — запчасть;
- `Supplier` — поставщик/склад;
- `Stock` — товарная позиция на складе;
- `Cart` и `CartItem` — корзина пользователя;
- `Order` и `OrderItem` — заказ пользователя.

## 1. Структура проекта

Основные директории и файлы:

- `manage.py` — запуск Django.
- `requirements.txt` — зависимости.
- `db.sqlite3` — база данных.
- `core/` — настройки и маршрутизация проекта.
- `parts/` — приложение с моделями, логикой и админкой.
- `templates/` — общие шаблоны.
- `static/` — статические файлы.

## 2. Файловая карта

- `core/urls.py` — маршруты проекта;
- `parts/models.py` — модели данных;
- `parts/views.py` — пользовательские сценарии;
- `parts/admin.py` — админ-конфигурация, импорт/экспорт;
- `parts/templates/parts/` — шаблоны страниц;
- `templates/admin/parts/order/change_form.html` — кастомный админ-шаблон для заказа;
- `templates/registration/login.html` — страница входа.

## 3. Модели и связи

### Supplier

```python
class Supplier(models.Model):
    name = models.CharField(max_length=200, unique=True, verbose_name='Поставщик (Склад)')
```

- уникальное имя склада/поставщика;
- связь: `Supplier` 1:N `Stock`.

### Part

```python
class Part(models.Model):
    article = models.CharField(max_length=100, verbose_name='Артикул', db_index=True)
    brand = models.CharField(max_length=100, verbose_name='Бренд', db_index=True)
```

- уникальность: `(article, brand)`;
- связь: `Part` 1:N `Stock`.

### Stock

```python
class Stock(models.Model):
    part = models.ForeignKey(Part, on_delete=models.CASCADE, verbose_name='Товар')
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, verbose_name='Поставщик')
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name='Цена')
    quantity = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(0)], verbose_name='Количество')
    date = models.DateField(verbose_name='Дата обновления', null=True, blank=True)
    is_sale = models.BooleanField(default=False, verbose_name='Распродажа')
```

- уникальность: `(part, supplier)`;
- связь: `Stock` N:1 `Part`, `Stock` N:1 `Supplier`;
- используется для поиска и добавления в корзину;
- `is_sale` определяет позиции распродажи.

### SaleStock

```python
class SaleStock(Stock):
    class Meta:
        proxy = True
```

- proxy-модель поверх `Stock`;
- отображает только `Stock` с `is_sale=True` в админке.

### Cart

```python
class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='cart')
    note = models.TextField(blank=True, verbose_name='Заметка')
```

- каждая корзина связана с одним пользователем;
- сохраняет пользовательскую заметку.

### CartItem

```python
class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    stock = models.ForeignKey(Stock, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
```

- связь: `Cart` 1:N `CartItem`, `Stock` 1:N `CartItem`;
- ограничивает: `(cart, stock)` уникально;
- при добавлении одного артикула с другим складом предыдущая позиция удаляется.

### Order

```python
class Order(models.Model):
    class Status(models.TextChoices):
        PROCESSING = 'processing', 'В сборке'
        ASSEMBLED = 'assembled', 'Собран'
        SHIPPED = 'shipped', 'Отправлен'

    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='Пользователь')
    total_items = models.PositiveIntegerField(default=0, verbose_name='Общее количество')
    total_price = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name='Общая сумма')
    note = models.TextField(blank=True, verbose_name='Заметка')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING, verbose_name='Статус')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Дата создания')
```

- заказ принадлежит пользователю;
- статус может быть `processing`, `assembled`, `shipped`;
- связь: `Order` 1:N `OrderItem`.

### OrderItem

```python
class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    stock = models.ForeignKey(Stock, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)], verbose_name='Заказано')
    assembled_quantity = models.PositiveIntegerField(validators=[MinValueValidator(0)], verbose_name='Собрано', null=True, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='Цена')
```

- `stock` защищено от удаления (`on_delete=models.PROTECT`);
- свойства:
  - `effective_quantity` возвращает `assembled_quantity`, если задано, иначе `quantity`;
  - `subtotal` = `price * effective_quantity`.

## 4. Логика приложения (Views)

### Поиск: `search(request)`

- берет GET-параметры `article` и `brand`;
- собирает список брендов из `Stock`;
- ищет `Stock` по точному `part__article__iexact` и/или `part__brand__iexact`;
- без фильтров возвращает пустой queryset;
- рендерит `parts/search.html`.

### Распродажа: `sale_list(request)`

- выбирает `Stock` с `is_sale=True`;
- сортирует по бренду и артикулу;
- рендерит `parts/sale.html`.

### Заказы: `orders_view(request)`

- требует авторизации;
- отображает заказы текущего пользователя;
- оптимизация: `prefetch_related('items__stock__part', 'items__stock__supplier')`;
- рендерит `parts/orders.html`.

### Учет: `accounting_view(request)`

- требует авторизацию;
- считает количество заказов, общее количество позиций и суммарную стоимость;
- рендерит `parts/accounting.html`.

### Страницы: `about_view(request)` и `contacts_view(request)`

- возвращают страницы `parts/about.html` и `parts/contacts.html`.

### Добавление в корзину: `add_to_cart(request)`

- POST-only;
- проверяет авторизацию;
- проверяет наличие `Stock` и цену;
- создает/получает корзину пользователя;
- удаляет другие позиции с тем же артикулом, но другим `stock`;
- создает или обновляет `CartItem`;
- ограничивает количество текущим остатком склада;
- сохраняет предупреждения и успехи через `messages`;
- редиректит обратно на страницу поиска с сохраненными фильтрами.

### Просмотр корзины: `cart_view(request)`

- требует авторизацию;
- создает корзину, если ее нет;
- считает `subtotal` и `grand_total` для всех позиций;
- рендерит `parts/cart.html`.

### Удаление позиции: `remove_from_cart(request, item_id)`

- POST-only;
- удаляет `CartItem` из корзины текущего пользователя;
- сообщает об удалении;
- редирект на корзину.

### Очистка корзины: `clear_cart(request)`

- POST-only;
- удаляет все позиции корзины;
- показывает сообщение о результате;
- редирект на корзину.

### Экспорт корзины: `export_cart_xlsx(request)`

- POST-only;
- требует авторизацию;
- экспортирует выбранные позиции или все, если `item_ids` отсутствуют;
- формирует XLSX с колонками `Бренд`, `Артикул`, `Склад`, `Цена`, `Количество`, `Сумма`;
- возвращает файл `cart.xlsx`.

### Экспорт заказа: `export_order_xlsx(request, order_id)`

- требует авторизацию;
- получает заказ пользователя и его позиции;
- формирует XLSX с деталями заказа;
- возвращает файл `order_<id>.xlsx`.

### Оформление заказа: `checkout(request)`

- POST-only;
- требует авторизацию;
- проверяет, что корзина не пуста;
- сохраняет заметку корзины;
- блокирует товары `select_for_update()`;
- проверяет цену и остаток для каждой позиции;
- считает `total_items` и `total_price`;
- создает `Order` и `OrderItem`;
- уменьшает `Stock.quantity` на количество заказа;
- очищает корзину и сбрасывает заметку;
- сообщает об успехе;
- перенаправляет на страницу заказов.

## 5. URL-карта

```python
from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path
from parts import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('django.contrib.auth.urls')),
    path('search/', views.search, name='search'),
    path('sale/', views.sale_list, name='sale'),
    path('orders/', views.orders_view, name='orders'),
    path('orders/<int:order_id>/export-xlsx/', views.export_order_xlsx, name='export_order_xlsx'),
    path('accounting/', views.accounting_view, name='accounting'),
    path('about/', views.about_view, name='about'),
    path('contacts/', views.contacts_view, name='contacts'),
    path('add-to-cart/', views.add_to_cart, name='add_to_cart'),
    path('cart/', views.cart_view, name='cart'),
    path('cart/<int:item_id>/remove/', views.remove_from_cart, name='remove_from_cart'),
    path('cart/clear/', views.clear_cart, name='clear_cart'),
    path('cart/export-xlsx/', views.export_cart_xlsx, name='export_cart_xlsx'),
    path('checkout/', views.checkout, name='checkout'),
    path('', lambda request: redirect('search'), name='home'),
]
```

## 6. Админка и импорт/экспорт

### Админ-конфигурация

- `StockAdmin` — админ для `Stock` с импортом/экспортом, фильтрами и действиями;
- `SaleStockAdmin` — админ для `SaleStock` (распродажа);
- `PartAdmin` — админ для `Part`;
- `SupplierAdmin` — админ для `Supplier`;
- `OrderAdmin` — админ для `Order` с inline-таблицей `OrderItem` и экспортом.

### Импорт/экспорт `Stock`

`StockResource` поддерживает импорты из XLSX/CSV:

- нормализация заголовков `АРТИКУЛ`, `БРЕНД`, `ЦЕНА`, `КОЛВО`, `СКЛАД`;
- поиск существующих `Part` и `Supplier`;
- обновление существующего `Stock` по `part + supplier`;
- создание `Part` и `Supplier`, если их нет;
- установка `is_sale=False` при обычном импорте.

`SaleStockResource` наследует `StockResource` и дополнительно выставляет `is_sale=True`.

### Пользовательские админ-действия

`StockAdmin` содержит:

- `delete_supplier_stock` — удаляет все остатки для выбранных поставщиков;
- `mark_as_sale` — помечает выбранные позиции как распродажу;
- `unmark_as_sale` — снимает отметку распродажи.

### Заказы в админке

`OrderAdmin`:

- использует `ExportMixin`;
- список полей: `id`, `user`, `total_items`, `total_price`, `status`, `created_at`;
- `status` редактируется прямо в списке;
- в поле `user` readonly после создания заказа;
- `OrderItemInline` отображает бренд, артикул, склад, цену, количество, собранное количество и сумму;
- `change_form_template` для кастомного админ-формата заказа.

## 7. Важные бизнес-правила

- поиск работает по точным совпадениям артикула и бренда;
- в корзине хранится не более одной позиции на каждый конкретный `Stock` и один артикул на одного пользователя;
- при оформлении заказа остатки склада уменьшаются;
- если в позиции нет цены, добавление в корзину запрещено;
- `OrderItem.effective_quantity` учитывает собранное количество, если оно есть.

## 8. Рекомендации

- проверить зависимости `django-import-export` и `tablib` в `requirements.txt`;
- в будущем можно расширить поиск на частичное совпадение артикула/бренда;
- стоит учесть, что `Stock.quantity` может быть `null` и тогда проверка остатков ведется аккуратно;
- при переходе на PostgreSQL проверьте работу `UniqueConstraint` и `DecimalField`.

---

> Документация обновлена по состоянию кода в `parts/models.py`, `parts/views.py`, `parts/admin.py` и `core/urls.py`.

Основной поток данных:

```text
Excel import
  -> Supplier
  -> Part
  -> Stock
  -> Search results
  -> CartItem
  -> OrderItem
  -> Stock.quantity decreases
```

## 6. Основные сценарии использования

### Сценарий 1: Администратор импортирует остатки

Файл Excel должен иметь колонки:

```text
АРТИКУЛ
БРЕНД
ЦЕНА
КОЛВО
СКЛАД
```

Поток:

```text
Django Admin
-> StockAdmin / SaleStockAdmin
-> StockResource
-> normalize row headers
-> find or create Part
-> find or create Supplier
-> find or create/update Stock
```

Если импорт идет через обычный раздел `Остатки`, то:

```text
is_sale = False
```

Если импорт идет через раздел `Распродажа`, то:

```text
is_sale = True
```

Важная деталь: предпросмотр импорта не должен записывать данные в базу. Это было исправлено, чтобы уменьшить риск ошибки SQLite `database is locked`.

### Сценарий 2: Пользователь ищет запчасть

URL:

```text
GET /search/
```

Параметры:

```text
article
brand
```

Пример:

```text
/search/?article=0986424794&brand=BOSCH
```

Поток:

```text
search.html form
-> views.search
-> Stock.objects.select_related('part', 'supplier')
-> filter by article/brand
-> render search.html
```

Если пользователь не ввел ни артикул, ни бренд, весь каталог не показывается. Это сделано, чтобы случайно не загрузить большую таблицу.

### Сценарий 3: Пользователь добавляет товар в корзину

URL:

```text
POST /add-to-cart/
```

Форма отправляет:

```text
stock_id
quantity
article
brand
csrfmiddlewaretoken
```

Поток:

```text
search.html or sale.html
-> POST add-to-cart
-> views.add_to_cart
-> check user authenticated
-> check Stock exists
-> check quantity > 0
-> check price is not None
-> get or create Cart
-> remove other suppliers for same Part
-> create/update CartItem
-> redirect back to search
```

Бизнес-правило:

```text
В корзине для одной запчасти должен быть выбран один поставщик.
```

Если пользователь добавил ту же запчасть от другого поставщика, старая позиция удаляется.

### Сценарий 4: Пользователь смотрит корзину

URL:

```text
GET /cart/
```

Поток:

```text
views.cart_view
-> get or create Cart
-> load CartItem + Stock + Part + Supplier
-> calculate subtotal per row
-> calculate grand_total
-> render cart.html
```

### Сценарий 5: Пользователь удаляет позицию из корзины

URL:

```text
POST /cart/<item_id>/remove/
```

Поток:

```text
cart.html
-> views.remove_from_cart
-> check current user's cart
-> delete CartItem
-> redirect cart
```

### Сценарий 6: Пользователь оформляет заказ

URL:

```text
POST /checkout/
```

Поток:

```text
cart.html
-> views.checkout
-> transaction.atomic
-> load cart items
-> check price exists
-> check enough stock.quantity
-> create Order
-> create OrderItem for each CartItem
-> decrease Stock.quantity
-> clear cart
-> redirect search
```

Критичная логика:

- Нельзя оформить товар без цены.
- Нельзя оформить количество больше остатка.
- Остаток уменьшается после оформления.
- Цена фиксируется в `OrderItem.price`.

### Сценарий 7: Администратор смотрит и экспортирует заказ

URL:

```text
/admin/parts/order/
```

Поток:

```text
OrderAdmin
-> OrderItemInline
-> show brand/article/supplier/price/quantity/subtotal
-> custom export-xlsx button
-> XLSX response
```

## 7. URL-карта проекта

| Method | URL | Назначение |
|---|---|---|
| GET | `/` | Redirect на `/search/`. |
| GET | `/search/` | Страница поиска. |
| GET | `/sale/` | Страница распродажи. |
| POST | `/add-to-cart/` | Добавить товар в корзину. |
| GET | `/cart/` | Посмотреть корзину. |
| POST | `/cart/<item_id>/remove/` | Удалить позицию из корзины. |
| POST | `/checkout/` | Оформить заказ. |
| GET/POST | `/accounts/login/` | Вход пользователя. |
| POST | `/accounts/logout/` | Выход пользователя. |
| GET/POST | `/admin/` | Django Admin. |

REST API в проекте нет. Все взаимодействие идет через HTML-формы и Django views.

## 8. Как frontend связан с backend

Frontend не отдельное приложение. Это Django templates.

```text
Browser
-> Django URL
-> view function
-> ORM query
-> render template
-> HTML response
```

Для действий:

```text
HTML form
-> POST
-> Django view
-> database write
-> redirect
-> messages framework
```

Шаблоны:

| Template | Роль |
|---|---|
| `base.html` | Общая шапка, меню, messages, CSS/Bootstrap. |
| `search.html` | Поиск и добавление в корзину. |
| `sale.html` | Список распродажи. |
| `cart.html` | Корзина, удаление позиции, оформление заказа. |
| `login.html` | Вход пользователя. |
| `change_form.html` | Дополнение страницы заказа в Django Admin. |

## 9. Админка: что важно

Главный файл:

```text
parts/admin.py
```

Ключевые классы:

| Класс | Зачем нужен |
|---|---|
| `StockResource` | Импорт/экспорт обычных остатков. |
| `SaleStockResource` | Импорт/экспорт распродажи. Наследуется от `StockResource`, но ставит `is_sale=True`. |
| `StockAdmin` | Управление остатками. |
| `SaleStockAdmin` | Управление распродажей. |
| `PartAdmin` | Управление запчастями. |
| `SupplierAdmin` | Управление поставщиками. |
| `OrderAdmin` | Управление заказами и экспорт XLSX. |
| `OrderItemInline` | Позиции заказа внутри страницы заказа. |

Импорт Excel:

```text
Excel row
-> before_import_row
-> normalized columns
-> get_or_init_instance
-> before_save_instance
-> save_instance
```

Особенность импорта:

- В `dry_run` не создаются реальные `Part`, `Supplier`, `Stock`.
- При подтверждении импорта они создаются или обновляются.
- Это важно для SQLite, чтобы не ловить блокировку базы при предпросмотре.

## 10. База данных простыми словами

Текущая база:

```text
SQLite: db.sqlite3
```

Главные таблицы:

```text
parts_supplier
parts_part
parts_stock
parts_cart
parts_cartitem
parts_order
parts_orderitem
auth_user
```

Если нужно понять состояние каталога, смотреть:

```text
parts_stock
parts_part
parts_supplier
```

Если нужно понять корзины:

```text
parts_cart
parts_cartitem
```

Если нужно понять заказы:

```text
parts_order
parts_orderitem
```

## 11. Зависимости

`requirements.txt`:

```text
Django>=5.2,<6.1
django-import-export>=4.0
tablib[xlsx]>=3.5
```

Технологии:

- Python 3.13;
- Django 6.0.4 в текущем окружении;
- SQLite;
- Django Admin;
- django-import-export;
- tablib;
- openpyxl через `tablib[xlsx]`;
- Bootstrap 5;
- Django Templates.

## 12. Как запустить локально

Перейти в проект:

```powershell
cd C:\Users\ilham.safarov\Documents\Codex\2026-05-04\django-core-settings-py-django-settings
```

Установить зависимости:

```powershell
python -m pip install -r requirements.txt
```

Применить миграции:

```powershell
python manage.py migrate
```

Запустить сервер:

```powershell
python manage.py runserver 127.0.0.1:8000
```

Открыть сайт:

```text
http://127.0.0.1:8000/search/
```

Открыть админку:

```text
http://127.0.0.1:8000/admin/
```

Текущий локальный админ:

```text
login: admin
password: admin12345
```

Остановить сервер:

```text
Ctrl + C
```

## 13. Типичные проблемы

### `database is locked`

Причина: SQLite занят другим процессом.

Обычно помогает:

1. Закрыть лишние вкладки импорта.
2. Остановить `runserver`.
3. Закрыть старые PowerShell-окна с Python/Django.
4. Запустить сервер заново.

Если проект будет использоваться несколькими людьми одновременно, нужно перейти на PostgreSQL.

### Пустой preview при импорте

Эта проблема уже исправлялась в `StockResource`: поля импорта должны быть связаны с реальными атрибутами или readonly-полями, чтобы preview показывал значения.

### Товар не добавляется в корзину

Проверить:

- пользователь авторизован;
- у `Stock.quantity` значение больше 0;
- у `Stock.price` не `None`;
- форма отправляет правильный `stock_id`.

### Заказ не оформляется

Проверить:

- корзина не пустая;
- у всех товаров есть цена;
- количество в корзине не больше остатка;
- база не заблокирована.

## 14. Что не реализовано

Сейчас нет:

- страницы регистрации;
- страницы "Мои заказы";
- изменения количества прямо в корзине;
- полноценного REST API;
- оплаты;
- доставки;
- ролей клиентов/менеджеров;
- production-настроек;
- PostgreSQL;
- автоматических тестов.

## 15. Ближайшие полезные TODO

1. Проверить импорт реального Excel-файла.
2. Добавить изменение количества в корзине.
3. Добавить страницу "Мои заказы".
4. Добавить удаление/редактирование товаров в публичном UI не нужно, оставить это в админке.
5. Добавить тесты для `add_to_cart` и `checkout`.
6. Перейти на PostgreSQL, если будет несколько пользователей одновременно.
7. Добавить пример Excel-файла в проект.

## 16. Мини-примеры данных

Поставщик:

```text
Supplier(name="MAIN WAREHOUSE")
```

Запчасть:

```text
Part(article="0986424794", brand="BOSCH")
```

Остаток:

```text
Stock(
  part="BOSCH 0986424794",
  supplier="MAIN WAREHOUSE",
  price=25.75,
  quantity=10,
  is_sale=False
)
```

Позиция корзины:

```text
CartItem(
  user="admin",
  stock="BOSCH 0986424794 / MAIN WAREHOUSE",
  quantity=2
)
```

Заказ:

```text
Order(user="admin")
OrderItem(
  stock="BOSCH 0986424794 / MAIN WAREHOUSE",
  quantity=2,
  price=25.75
)
```

Excel для импорта:

| АРТИКУЛ | БРЕНД | ЦЕНА | КОЛВО | СКЛАД |
|---|---|---:|---:|---|
| 0986424794 | BOSCH | 25.75 | 10 | MAIN WAREHOUSE |
| HU719/7X | MANN | 8.50 | 4 | SALE STOCK |
| OC90 | KNECHT | 6.20 | 15 | MAIN WAREHOUSE |

## 17. Если AI продолжает разработку

Начинать изучение в таком порядке:

1. `parts/models.py` - понять данные.
2. `parts/views.py` - понять пользовательские сценарии.
3. `parts/admin.py` - понять импорт, экспорт и админку.
4. `core/urls.py` - понять маршруты.
5. `parts/templates/parts/*.html` - понять UI.

Главные инварианты, которые нельзя случайно сломать:

- `Part` уникален по `article + brand`.
- `Stock` уникален по `part + supplier`.
- `Cart` один на пользователя.
- `CartItem` уникален по `cart + stock`.
- Нельзя оформлять заказ без цены.
- Нельзя оформлять больше, чем есть на складе.
- `OrderItem.price` должен хранить цену на момент заказа.
- Предпросмотр импорта не должен записывать данные в базу.

