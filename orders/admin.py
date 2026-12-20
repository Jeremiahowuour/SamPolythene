from django.contrib import admin

from .models import CustomerComplaint, HouseOrder, HouseOrderItem, MasterOrder, MpesaLog


class HouseOrderItemInline(admin.TabularInline):
    model = HouseOrderItem
    extra = 0
    readonly_fields = ('product', 'quantity', 'unit_buying_price', 'unit_selling_price', 'line_total', 'line_profit')


@admin.register(MasterOrder)
class MasterOrderAdmin(admin.ModelAdmin):
    list_display = ('master_order_number', 'customer_name', 'grand_total', 'payment_status', 'payment_method', 'created_at')
    list_filter = ('payment_status', 'payment_method', 'fulfillment_zone')


@admin.register(HouseOrder)
class HouseOrderAdmin(admin.ModelAdmin):
    list_display = ('house_receipt_number', 'house', 'house_revenue', 'house_profit', 'paid', 'fulfillment_status')
    list_filter = ('house', 'paid', 'fulfillment_status')
    inlines = [HouseOrderItemInline]


@admin.register(MpesaLog)
class MpesaLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'master_order', 'receipt_number', 'checkout_request_id')


@admin.register(CustomerComplaint)
class CustomerComplaintAdmin(admin.ModelAdmin):
    list_display = ('master_order', 'status', 'created_at', 'resolved_at')
    list_filter = ('status', 'created_at')
    search_fields = ('master_order__master_order_number', 'master_order__customer_name', 'message')
    readonly_fields = ('master_order', 'message', 'created_at')
