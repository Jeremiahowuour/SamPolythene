from django.urls import path

from . import views

urlpatterns = [
    path('', views.storefront, name='storefront'),
    path('category/<slug:slug>/', views.category_detail, name='category_detail'),
    path('item/<int:product_id>/', views.product_detail, name='product_detail'),
    path('cart/', views.cart, name='cart'),
    path('cart/add/<int:product_id>/', views.add_to_cart, name='add_to_cart'),
    path('cart/update/<int:product_id>/', views.update_cart, name='update_cart'),
    path('cart/remove/<int:product_id>/', views.remove_from_cart, name='remove_from_cart'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('dashboard/notifications/', views.dashboard_notifications, name='dashboard_notifications'),
    path('owner/', views.owner_administration, name='owner_administration'),
    path('owner/settings/', views.store_settings, name='store_settings'),
    path('inventory/stock/', views.stock_movement, name='stock_movement'),
    path('inventory/expiry/', views.expiry_list, name='expiry_list'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('products/', views.product_list, name='product_list'),
    path('products/add/', views.product_create, name='product_create'),
    path('products/<int:product_id>/edit/', views.product_edit, name='product_edit'),
    path('products/<int:product_id>/delete/', views.product_delete, name='product_delete'),
    path('categories/manage/', views.category_list, name='category_list'),
    path('categories/add/', views.category_create, name='category_create'),
    path('categories/<int:category_id>/edit/', views.category_edit, name='category_edit'),
    path('categories/<int:category_id>/delete/', views.category_delete, name='category_delete'),
    path('staff/', views.staff_list, name='staff_list'),
    path('staff/add/', views.staff_create, name='staff_create'),
    path('staff/<int:user_id>/edit/', views.staff_edit, name='staff_edit'),
    path('staff/<int:user_id>/delete/', views.staff_delete, name='staff_delete'),
]
