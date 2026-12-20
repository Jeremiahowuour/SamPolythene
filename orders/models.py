from django.db import models

from store.models import House, Product


class MasterOrder(models.Model):
    class FulfillmentZone(models.TextChoices):
        PICKUP = 'PICKUP', 'Pickup in Sare-Awendo'
        AWENDO_LOCAL = 'AWENDO_LOCAL', 'Awendo Local'
        OUTSIDE_AWENDO = 'OUTSIDE_AWENDO', 'Outside Awendo'

    class PaymentMethod(models.TextChoices):
        MPESA_STK = 'MPESA_STK', 'M-Pesa STK Push'
        CASH = 'CASH', 'Cash'

    class PaymentStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PAID = 'PAID', 'Paid'
        FAILED = 'FAILED', 'Failed'

    master_order_number = models.CharField(max_length=30, unique=True)
    customer_name = models.CharField(max_length=150)
    customer_phone = models.CharField(max_length=20)
    fulfillment_zone = models.CharField(max_length=20, choices=FulfillmentZone.choices)
    delivery_notes = models.TextField(blank=True)
    grand_total = models.DecimalField(max_digits=14, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices)
    payment_status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    mpesa_receipt = models.CharField(max_length=30, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.master_order_number


class HouseOrder(models.Model):
    class FulfillmentStatus(models.TextChoices):
        NEW = 'NEW', 'New'
        PACKING = 'PACKING', 'Packing'
        READY = 'READY', 'Ready'
        COMPLETED = 'COMPLETED', 'Completed'

    house = models.ForeignKey(House, on_delete=models.PROTECT, related_name='house_orders')
    master_order = models.ForeignKey(MasterOrder, on_delete=models.PROTECT, related_name='house_orders')
    house_receipt_number = models.CharField(max_length=30, unique=True)
    house_revenue = models.DecimalField(max_digits=14, decimal_places=2)
    house_cost = models.DecimalField(max_digits=14, decimal_places=2)
    house_profit = models.DecimalField(max_digits=14, decimal_places=2)
    fulfillment_status = models.CharField(max_length=20, choices=FulfillmentStatus.choices, default=FulfillmentStatus.NEW)
    print_count = models.PositiveIntegerField(default=0)
    paid = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.house_receipt_number


class HouseOrderItem(models.Model):
    house_order = models.ForeignKey(HouseOrder, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_buying_price = models.DecimalField(max_digits=12, decimal_places=2)
    unit_selling_price = models.DecimalField(max_digits=12, decimal_places=2)
    line_total = models.DecimalField(max_digits=14, decimal_places=2)
    line_profit = models.DecimalField(max_digits=14, decimal_places=2)


class CustomerComplaint(models.Model):
    class Status(models.TextChoices):
        OPEN = 'OPEN', 'Open'
        IN_PROGRESS = 'IN_PROGRESS', 'In progress'
        RESOLVED = 'RESOLVED', 'Resolved'

    master_order = models.ForeignKey(
        MasterOrder, on_delete=models.CASCADE, related_name='complaints'
    )
    message = models.TextField(max_length=2000)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['status', 'created_at']

    def __str__(self):
        return f'{self.master_order.master_order_number}: {self.get_status_display()}'


class MpesaLog(models.Model):
    master_order = models.ForeignKey(MasterOrder, null=True, blank=True, on_delete=models.SET_NULL)
    checkout_request_id = models.CharField(max_length=100, blank=True)
    merchant_request_id = models.CharField(max_length=100, blank=True)
    receipt_number = models.CharField(max_length=30, blank=True)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
