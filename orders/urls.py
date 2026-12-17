from django.urls import path

from . import views

urlpatterns = [
    path('checkout/', views.checkout, name='checkout'),
    path('confirmation/<str:master_order_number>/', views.order_confirmation, name='order_confirmation'),
    path('receipt/<str:receipt_number>/', views.receipt, name='receipt'),
    path('mpesa/callback/', views.mpesa_callback, name='mpesa_callback'),
    path('cash-paid/<str:receipt_number>/', views.mark_cash_paid, name='mark_cash_paid'),
]
