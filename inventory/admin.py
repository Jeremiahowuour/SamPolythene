from django.contrib import admin

from .models import StockMovement


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'house', 'product', 'movement_type', 'quantity', 'recorded_by')
    list_filter = ('house', 'movement_type')
