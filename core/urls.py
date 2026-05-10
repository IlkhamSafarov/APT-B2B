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

    # НОВАЯ СТРОКА:
    path('cart/<int:item_id>/update/', views.update_cart_quantity, name='update_cart_quantity'),
    
    path('cart/clear/', views.clear_cart, name='clear_cart'),
    path('cart/export-xlsx/', views.export_cart_xlsx, name='export_cart_xlsx'),
    path('checkout/', views.checkout, name='checkout'),
    path('', lambda request: redirect('search'), name='home'),
]
