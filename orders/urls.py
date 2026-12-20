from django.urls import path

from . import views

urlpatterns = [
    path('checkout/', views.checkout, name='checkout'),
    path('pos/', views.pos, name='pos'),
    path('confirmation/<str:master_order_number>/', views.order_confirmation, name='order_confirmation'),
    path('confirmation/<str:master_order_number>/complain/', views.create_order_complaint, name='create_order_complaint'),
    path('receipt/<str:receipt_number>/', views.receipt, name='receipt'),
    path('mpesa/callback/', views.mpesa_callback, name='mpesa_callback'),
    path('cash-paid/<str:receipt_number>/', views.mark_cash_paid, name='mark_cash_paid'),
    path('accept/<str:receipt_number>/', views.accept_house_order, name='accept_house_order'),
    path('complaints/<int:complaint_id>/resolve/', views.resolve_complaint, name='resolve_complaint'),
]
