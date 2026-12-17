from django.conf import settings
from django.db import models

from store.models import House, Product


class StockMovement(models.Model):
    class MovementType(models.TextChoices):
        STOCK_IN = 'STOCK_IN', 'Stock In'
        SALE_OUT = 'SALE_OUT', 'Sale Out'
        MANUAL_OUT = 'MANUAL_OUT', 'Manual Out'
        ADJUSTMENT = 'ADJUSTMENT', 'Adjustment'

    house = models.ForeignKey(House, on_delete=models.PROTECT, related_name='stock_movements')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='stock_movements')
    movement_type = models.CharField(max_length=20, choices=MovementType.choices)
    quantity = models.IntegerField()
    unit_cost_snapshot = models.DecimalField(max_digits=12, decimal_places=2)
    reference_note = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
