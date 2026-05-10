from decimal import Decimal, InvalidOperation
import logging

from django.contrib import admin
from django.contrib.admin.utils import unquote
from django.http import HttpResponse
from django.urls import path
from django.utils.html import format_html
from import_export import fields, resources
from import_export.admin import ExportMixin, ImportExportModelAdmin
from import_export.formats.base_formats import XLSX
from tablib import Dataset

from .models import Order, OrderItem, Part, SaleStock, Stock, Supplier

logger = logging.getLogger(__name__)


class StockResource(resources.ModelResource):
    article = fields.Field(attribute='part__article', column_name='АРТИКУЛ', readonly=True)
    brand = fields.Field(attribute='part__brand', column_name='БРЕНД', readonly=True)
    price = fields.Field(attribute='price', column_name='ЦЕНА')
    quantity = fields.Field(attribute='quantity', column_name='КОЛВО')
    supplier_name = fields.Field(attribute='supplier__name', column_name='СКЛАД', readonly=True)

    class Meta:
        model = Stock
        fields = ('article', 'brand', 'price', 'quantity', 'supplier_name')
        export_order = ('article', 'brand', 'price', 'quantity', 'supplier_name')
        import_id_fields = ()
        skip_unchanged = True
        report_skipped = True

    def before_import(self, dataset, **kwargs):
        logger.info('Import headers: %s', dataset.headers)

    def before_import_row(self, row, **kwargs):
        normalized = {str(k).strip().upper(): v for k, v in row.items()}
        row['АРТИКУЛ'] = normalized.get('АРТИКУЛ')
        row['БРЕНД'] = normalized.get('БРЕНД')
        row['ЦЕНА'] = normalized.get('ЦЕНА')
        row['КОЛВО'] = normalized.get('КОЛВО') or normalized.get('КОЛВА')
        row['СКЛАД'] = normalized.get('СКЛАД')

    def skip_row(self, instance, original, row, import_validation_errors=None):
        return not row.get('АРТИКУЛ')

    def get_or_init_instance(self, instance_loader, row):
        article = self._clean_text(row.get('АРТИКУЛ'))
        brand = self._clean_text(row.get('БРЕНД'))
        supplier_name = self._clean_text(row.get('СКЛАД')) or 'UNKNOWN'

        part = Part.objects.filter(article=article, brand=brand).first()
        supplier = Supplier.objects.filter(name=supplier_name).first()
        if part is not None and supplier is not None:
            stock = Stock.objects.filter(part=part, supplier=supplier).first()
            if stock is not None:
                return stock, False

        stock = Stock(
            part=part or Part(article=article, brand=brand),
            supplier=supplier or Supplier(name=supplier_name),
        )
        return stock, True

    def save_instance(self, instance, is_create, row, **kwargs):
        if kwargs.get('dry_run'):
            self.before_save_instance(instance, row, **kwargs)
            self.after_save_instance(instance, row, **kwargs)
            return
        return super().save_instance(instance, is_create, row, **kwargs)

    def before_save_instance(self, instance, row, **kwargs):
        if not kwargs.get('dry_run'):
            article = self._clean_text(row.get('АРТИКУЛ'))
            brand = self._clean_text(row.get('БРЕНД'))
            supplier_name = self._clean_text(row.get('СКЛАД')) or 'UNKNOWN'
            instance.part, _ = Part.objects.get_or_create(article=article, brand=brand)
            instance.supplier, _ = Supplier.objects.get_or_create(name=supplier_name)

        instance.price = self._clean_decimal(row.get('ЦЕНА'))
        instance.quantity = self._clean_int(row.get('КОЛВО'))
        instance.is_sale = False

    def dehydrate_article(self, obj):
        return obj.part.article

    def dehydrate_brand(self, obj):
        return obj.part.brand

    def dehydrate_supplier_name(self, obj):
        return obj.supplier.name

    @staticmethod
    def _clean_text(value):
        if value is None:
            return ''
        return str(value).strip()

    @staticmethod
    def _clean_decimal(value):
        if value in (None, ''):
            return None
        text = str(value).replace(',', '.').strip()
        try:
            return Decimal(text)
        except InvalidOperation:
            return None

    @staticmethod
    def _clean_int(value):
        if value in (None, ''):
            return 0
        try:
            return max(0, int(Decimal(str(value).replace(',', '.').strip())))
        except (InvalidOperation, ValueError):
            return 0


class SaleStockResource(StockResource):
    def before_save_instance(self, instance, row, **kwargs):
        super().before_save_instance(instance, row, **kwargs)
        instance.is_sale = True


class StockAdminMixin:
    list_display = ('get_article', 'get_brand', 'price', 'quantity', 'supplier', 'date', 'is_sale')
    list_filter = ('is_sale', 'supplier', 'part__brand')
    search_fields = ('part__article', 'part__brand', 'supplier__name')
    list_select_related = ('part', 'supplier')

    @admin.display(description='АРТИКУЛ', ordering='part__article')
    def get_article(self, obj):
        return obj.part.article if obj.part_id else '-'

    @admin.display(description='БРЕНД', ordering='part__brand')
    def get_brand(self, obj):
        return obj.part.brand if obj.part_id else '-'


@admin.register(Stock)
class StockAdmin(StockAdminMixin, ImportExportModelAdmin):
    resource_class = StockResource
    actions = ('delete_supplier_stock', 'mark_as_sale', 'unmark_as_sale')

    @admin.action(description='Удалить все товары выбранных поставщиков')
    def delete_supplier_stock(self, request, queryset):
        suppliers = queryset.values_list('supplier', flat=True).distinct()
        count, _ = Stock.objects.filter(supplier__in=suppliers).delete()
        self.message_user(request, f'Удалено записей: {count}')

    @admin.action(description='Отметить как распродажу')
    def mark_as_sale(self, request, queryset):
        updated = queryset.update(is_sale=True)
        self.message_user(request, f'Обновлено записей: {updated}')

    @admin.action(description='Убрать из распродажи')
    def unmark_as_sale(self, request, queryset):
        updated = queryset.update(is_sale=False)
        self.message_user(request, f'Обновлено записей: {updated}')


@admin.register(SaleStock)
class SaleStockAdmin(StockAdminMixin, ImportExportModelAdmin):
    resource_class = SaleStockResource

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_sale=True)


@admin.register(Part)
class PartAdmin(admin.ModelAdmin):
    list_display = ('article', 'brand')
    search_fields = ('article', 'brand')


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    ordering = ('id',)
    fields = (
        'col_brand',
        'col_article',
        'col_supplier',
        'price',
        'quantity',
        'assembled_quantity',
        'col_subtotal',
    )
    readonly_fields = ('col_brand', 'col_article', 'col_supplier', 'price', 'quantity', 'col_subtotal')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('stock__part', 'stock__supplier')

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description='Бренд')
    def col_brand(self, obj):
        return obj.stock.part.brand if obj.stock_id and obj.stock.part_id else '-'

    @admin.display(description='Артикул')
    def col_article(self, obj):
        return obj.stock.part.article if obj.stock_id and obj.stock.part_id else '-'

    @admin.display(description='Склад')
    def col_supplier(self, obj):
        return obj.stock.supplier.name if obj.stock_id else '-'

    @admin.display(description='Сумма')
    def col_subtotal(self, obj):
        return obj.subtotal


class OrderResource(resources.ModelResource):
    items = fields.Field(column_name='СПИСОК')

    class Meta:
        model = Order
        fields = ('id', 'user', 'total_items', 'total_price', 'status', 'note', 'created_at', 'items')
        export_order = ('id', 'user', 'total_items', 'total_price', 'status', 'note', 'created_at', 'items')

    def dehydrate_items(self, obj):
        lines = []
        for it in obj.items.select_related('stock__part', 'stock__supplier').all():
            lines.append(
                f'{it.stock.part.brand} {it.stock.part.article} | '
                f'{it.stock.supplier.name} | {it.effective_quantity} шт | {it.price} = {it.subtotal}'
            )
        return '\n'.join(lines)


@admin.register(Order)
class OrderAdmin(ExportMixin, admin.ModelAdmin):
    change_form_template = 'admin/parts/order/change_form.html'
    resource_class = OrderResource
    list_display = ('id', 'user', 'total_items', 'total_price', 'status', 'created_at')
    list_editable = ('status',)
    list_filter = ('status', 'created_at')
    search_fields = ('user__username', 'user__email')
    fields = ('user', 'total_items', 'total_price', 'status', 'note', 'created_at')
    readonly_fields = ('total_items', 'total_price', 'note', 'created_at')
    inlines = (OrderItemInline,)
    date_hierarchy = 'created_at'

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user').prefetch_related('items')

    def get_readonly_fields(self, request, obj=None):
        fields = list(self.readonly_fields)
        if obj is not None:
            fields.insert(0, 'user')
        return fields

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if form.instance.pk:
            self._recalculate_order_totals(form.instance)

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        extra_context = extra_context or {}
        if object_id is not None:
            obj = self.get_object(request, unquote(str(object_id)))
            if obj is not None:
                extra_context['order_footer_line'] = self._format_order_footer(obj)
        return super().changeform_view(request, object_id, form_url, extra_context)

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                '<path:object_id>/export-xlsx/',
                self.admin_site.admin_view(self.export_xlsx_view),
                name='parts_order_export_xlsx',
            ),
        ]
        return custom + urls

    def export_xlsx_view(self, request, object_id):
        obj = self.get_object(request, unquote(str(object_id)))
        if obj is None:
            return HttpResponse('Order not found', status=404)

        dataset = Dataset(headers=['Бренд', 'Артикул', 'Склад', 'Цена', 'Заказано', 'Собрано', 'Сумма'])
        for it in obj.items.select_related('stock__part', 'stock__supplier').order_by('id'):
            dataset.append([
                it.stock.part.brand,
                it.stock.part.article,
                it.stock.supplier.name,
                it.price,
                it.quantity,
                it.effective_quantity,
                it.subtotal,
            ])

        fmt = XLSX()
        response = HttpResponse(fmt.export_data(dataset), content_type=fmt.get_content_type())
        response['Content-Disposition'] = f'attachment; filename="order_{obj.pk}.xlsx"'
        return response

    @staticmethod
    def _format_order_footer(obj):
        return format_html(
            '<p class="help" style="margin-top:1em;font-size:14px;">'
            '<strong>Позиций: {}. Итого: {}</strong></p>',
            obj.total_items,
            obj.total_price,
        )

    @staticmethod
    def _recalculate_order_totals(order):
        total_items = 0
        total_price = Decimal('0.00')
        for item in order.items.all():
            total_items += item.effective_quantity
            total_price += item.subtotal
        order.total_items = total_items
        order.total_price = total_price
        order.save(update_fields=['total_items', 'total_price'])
