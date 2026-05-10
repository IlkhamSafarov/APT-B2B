from decimal import Decimal
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from import_export.formats.base_formats import XLSX
from tablib import Dataset
from django.contrib.auth.decorators import login_required

from .models import Cart, CartItem, Order, OrderItem, Stock


def search(request):
    query = (request.GET.get('article') or '').strip()
    selected_brand = (request.GET.get('brand') or '').strip()
    brands = (
        Stock.objects.order_by('part__brand')
        .values_list('part__brand', flat=True)
        .distinct()
    )

    results = Stock.objects.select_related('part', 'supplier')
    if query:
        results = results.filter(part__article__iexact=query)
    if selected_brand:
        results = results.filter(part__brand__iexact=selected_brand)
    if not query and not selected_brand:
        results = Stock.objects.none()

    return render(request, 'parts/search.html', {
        'results': results,
        'results_count': results.count() if (query or selected_brand) else 0,
        'query': query,
        'brands': brands,
        'selected_brand': selected_brand,
    })


def sale_list(request):
    results = (
        Stock.objects.filter(is_sale=True)
        .select_related('part', 'supplier')
        .order_by('part__brand', 'part__article')
    )
    return render(request, 'parts/sale.html', {'results': results})


def orders_view(request):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('orders'))

    orders = (
        Order.objects.filter(user=request.user)
        .prefetch_related('items__stock__part', 'items__stock__supplier')
        .order_by('-created_at')
    )
    return render(request, 'parts/orders.html', {'orders': orders})


def accounting_view(request):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('accounting'))

    orders = Order.objects.filter(user=request.user).prefetch_related('items')
    orders_count = orders.count()
    items_count = sum(order.total_items for order in orders)
    grand_total = sum((order.total_price for order in orders), Decimal('0.00'))

    return render(request, 'parts/accounting.html', {
        'orders_count': orders_count,
        'items_count': items_count,
        'grand_total': grand_total,
    })


def about_view(request):
    return render(request, 'parts/about.html')


def contacts_view(request):
    return render(request, 'parts/contacts.html')


@require_POST
def add_to_cart(request):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('search'))

    stock = get_object_or_404(Stock.objects.select_related('part'), pk=request.POST.get('stock_id'))
    if not stock.quantity:
        messages.error(request, 'Этой позиции нет в наличии.')
        return _redirect_back_to_search(request)
    if stock.price is None:
        messages.error(request, 'Для этой позиции не указана цена.')
        return _redirect_back_to_search(request)

    try:
        requested_quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        requested_quantity = 1
    requested_quantity = max(1, requested_quantity)

    cart, _ = Cart.objects.get_or_create(user=request.user)

    CartItem.objects.filter(
        cart=cart,
        stock__part_id=stock.part_id,
    ).exclude(stock_id=stock.id).delete()

    item, created = CartItem.objects.get_or_create(cart=cart, stock=stock)
    new_quantity = requested_quantity if created else item.quantity + requested_quantity
    item.quantity = min(new_quantity, stock.quantity)
    item.save()

    if new_quantity > stock.quantity:
        messages.warning(request, f'В корзину добавлено максимум доступного количества: {stock.quantity}.')
    else:
        messages.success(request, 'Товар добавлен в корзину.')

    return _redirect_back_to_search(request)


def cart_view(request):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('cart'))

    cart, _ = Cart.objects.get_or_create(user=request.user)
    rows = []
    grand_total = Decimal('0.00')
    for line in cart.items.select_related('stock__part', 'stock__supplier'):
        price = line.stock.price
        subtotal = price * line.quantity if price is not None else None
        if subtotal is not None:
            grand_total += subtotal
        rows.append({'line': line, 'subtotal': subtotal})

    return render(request, 'parts/cart.html', {
        'cart': cart,
        'cart_rows': rows,
        'grand_total': grand_total,
    })


@require_POST
def remove_from_cart(request, item_id):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('cart'))

    cart = get_object_or_404(Cart, user=request.user)
    get_object_or_404(CartItem, pk=item_id, cart=cart).delete()
    messages.success(request, 'Позиция удалена из корзины.')
    return redirect('cart')


@require_POST
def clear_cart(request):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('cart'))

    cart = Cart.objects.filter(user=request.user).first()
    if cart:
        deleted, _ = cart.items.all().delete()
        if deleted:
            messages.success(request, 'Корзина полностью очищена.')
        else:
            messages.info(request, 'Корзина уже пустая.')
    return redirect('cart')


@require_POST
def export_cart_xlsx(request):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('cart'))

    cart = Cart.objects.filter(user=request.user).first()
    if not cart or not cart.items.exists():
        messages.warning(request, 'Корзина пуста.')
        return redirect('cart')

    items = _cart_items_from_selection(cart, request.POST.getlist('item_ids'), fallback_to_all=True)
    if not items:
        messages.warning(request, 'Нет позиций для экспорта.')
        return redirect('cart')

    dataset = Dataset(headers=['Бренд', 'Артикул', 'Склад', 'Цена', 'Количество', 'Сумма'])
    for item in items:
        price = item.stock.price
        subtotal = price * item.quantity if price is not None else ''
        dataset.append([
            item.stock.part.brand,
            item.stock.part.article,
            item.stock.supplier.name,
            price if price is not None else '',
            item.quantity,
            subtotal,
        ])

    fmt = XLSX()
    response = HttpResponse(fmt.export_data(dataset), content_type=fmt.get_content_type())
    response['Content-Disposition'] = 'attachment; filename="cart.xlsx"'
    return response


def export_order_xlsx(request, order_id):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('orders'))

    order = get_object_or_404(
        Order.objects.prefetch_related('items__stock__part', 'items__stock__supplier'),
        pk=order_id,
        user=request.user,
    )

    dataset = Dataset(headers=['Бренд', 'Артикул', 'Склад', 'Цена', 'Заказано', 'Собрано', 'Сумма'])
    for item in order.items.all():
        dataset.append([
            item.stock.part.brand,
            item.stock.part.article,
            item.stock.supplier.name,
            item.price,
            item.quantity,
            item.effective_quantity,
            item.subtotal,
        ])
    dataset.append(['', '', '', '', '', 'Итого', order.total_price])

    fmt = XLSX()
    response = HttpResponse(fmt.export_data(dataset), content_type=fmt.get_content_type())
    response['Content-Disposition'] = f'attachment; filename="order_{order.pk}.xlsx"'
    return response


@require_POST
@transaction.atomic
def checkout(request):
    if not request.user.is_authenticated:
        return redirect_to_login(reverse('cart'))

    cart = Cart.objects.filter(user=request.user).first()
    if not cart or not cart.items.exists():
        messages.warning(request, 'Корзина пуста.')
        return redirect('cart')

    cart.note = (request.POST.get('note') or '').strip()
    cart.save(update_fields=['note'])

    items = list(
        cart.items.select_related('stock__part', 'stock__supplier')
        .select_for_update()
        .order_by('id')
    )
    if not items:
        messages.warning(request, 'Корзина пуста.')
        return redirect('cart')

    total_items = 0
    total_price = Decimal('0.00')
    for item in items:
        if item.stock.price is None:
            messages.error(request, f'У позиции {item.stock.part.article} не указана цена.')
            return redirect('cart')
        if item.stock.quantity is not None and item.quantity > item.stock.quantity:
            messages.error(request, f'Недостаточно товара {item.stock.part.article} на складе.')
            return redirect('cart')
        total_items += item.quantity
        total_price += item.stock.price * item.quantity

    order = Order.objects.create(
        user=request.user,
        total_items=total_items,
        total_price=total_price,
        note=cart.note,
    )
    for item in items:
        OrderItem.objects.create(
            order=order,
            stock=item.stock,
            quantity=item.quantity,
            assembled_quantity=item.quantity,
            price=item.stock.price,
        )
        if item.stock.quantity is not None:
            item.stock.quantity -= item.quantity
            item.stock.save(update_fields=['quantity'])

    cart.items.all().delete()
    cart.note = ''
    cart.save(update_fields=['note'])
    messages.success(request, f'Заказ #{order.id} оформлен.')
    return redirect('orders')


def _cart_items_from_selection(cart, selected_ids, fallback_to_all=False):
    queryset = cart.items.select_related('stock__part', 'stock__supplier').order_by('id')
    valid_ids = []
    for raw_id in selected_ids:
        try:
            valid_ids.append(int(raw_id))
        except (TypeError, ValueError):
            continue
    if valid_ids:
        return queryset.filter(pk__in=valid_ids)
    if fallback_to_all:
        return queryset
    return queryset.none()


def _redirect_back_to_search(request):
    url = reverse('search')
    params = {}
    article = (request.POST.get('article') or '').strip()
    brand = (request.POST.get('brand') or '').strip()
    if article:
        params['article'] = article
    if brand:
        params['brand'] = brand
    if params:
        url = f'{url}?{urlencode(params)}'
    return redirect(url)


@login_required
@require_POST
def update_cart_quantity(request, item_id):
    # Находим позицию в корзине текущего пользователя
    cart_item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
    
    try:
        # ВАЖНО: Получаем количество по уникальному имени поля
        new_quantity = int(request.POST.get(f'quantity_{item_id}', 1))
        
        if new_quantity > 0:
            # Проверка остатка на складе
            if new_quantity <= cart_item.stock.quantity:
                cart_item.quantity = new_quantity
                cart_item.save()
                messages.success(request, f'Количество для {cart_item.stock.part.article} обновлено.')
            else:
                messages.error(request, f'На складе всего {cart_item.stock.quantity} шт.')
        else:
            messages.error(request, 'Количество должно быть больше нуля.')
            
    except ValueError:
        messages.error(request, 'Введите корректное число.')

    return redirect('cart')    
