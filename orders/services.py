from datetime import date
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from inventory.models import StockMovement
from store.models import House

from .models import HouseOrder, HouseOrderItem, MasterOrder


def next_master_number():
    year = timezone.localdate().year
    count = MasterOrder.objects.filter(master_order_number__startswith=f'ORD-{year}-').count() + 1
    return f'ORD-{year}-{count:05d}'


def next_receipt_number(house):
    year = timezone.localdate().year
    count = HouseOrder.objects.filter(house_receipt_number__startswith=f'{house.receipt_prefix}-{year}-').count() + 1
    return f'{house.receipt_prefix}-{year}-{count:05d}'


@transaction.atomic
def create_split_order(cart_items, customer_name, customer_phone, fulfillment_zone, delivery_notes, payment_method):
    def price(product, field):
        return Decimal(str(getattr(product, field)))

    def line_revenue(item):
        return price(item['product'], 'selling_price') * item['quantity']

    master = MasterOrder.objects.create(
        master_order_number=next_master_number(),
        customer_name=customer_name,
        customer_phone=customer_phone,
        fulfillment_zone=fulfillment_zone,
        delivery_notes=delivery_notes,
        grand_total=sum((line_revenue(item) for item in cart_items), Decimal('0')),
        payment_method=payment_method,
    )

    grouped = {}
    for item in cart_items:
        grouped.setdefault(item['product'].house_id, []).append(item)

    for house_id, items in grouped.items():
        house = House.objects.get(id=house_id)
        revenue = sum((line_revenue(item) for item in items), Decimal('0'))
        cost = sum((price(item['product'], 'buying_price') * item['quantity'] for item in items), Decimal('0'))
        house_order = HouseOrder.objects.create(
            house=house,
            master_order=master,
            house_receipt_number=next_receipt_number(house),
            house_revenue=revenue,
            house_cost=cost,
            house_profit=revenue - cost,
        )
        for item in items:
            product = item['product']
            quantity = item['quantity']
            line_total = price(product, 'selling_price') * quantity
            line_profit = (price(product, 'selling_price') - price(product, 'buying_price')) * quantity
            HouseOrderItem.objects.create(
                house_order=house_order,
                product=product,
                quantity=quantity,
                unit_buying_price=product.buying_price,
                unit_selling_price=product.selling_price,
                line_total=line_total,
                line_profit=line_profit,
            )
    return master


@transaction.atomic
def mark_house_paid(house_order, user, mpesa_receipt=''):
    if house_order.paid:
        return

    for item in house_order.items.select_related('product').select_for_update():
        product = item.product
        if product.current_stock < item.quantity:
            raise ValueError(f'Insufficient stock for {product.name}')

    for item in house_order.items.select_related('product'):
        product = item.product
        product.current_stock -= item.quantity
        product.save(update_fields=['current_stock'])
        StockMovement.objects.create(
            house=house_order.house,
            product=product,
            movement_type=StockMovement.MovementType.SALE_OUT,
            quantity=-item.quantity,
            unit_cost_snapshot=item.unit_buying_price,
            reference_note=f'Receipt {house_order.house_receipt_number}',
            recorded_by=user,
        )

    now = timezone.now()
    house_order.paid = True
    house_order.paid_at = now
    house_order.save(update_fields=['paid', 'paid_at'])
    master = house_order.master_order
    if not master.house_orders.filter(paid=False).exists():
        master.payment_status = MasterOrder.PaymentStatus.PAID
        master.paid_at = now
        if mpesa_receipt:
            master.mpesa_receipt = mpesa_receipt
        master.save(update_fields=['payment_status', 'paid_at', 'mpesa_receipt'])
