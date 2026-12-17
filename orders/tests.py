from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from inventory.models import StockMovement
from orders.models import MasterOrder
from orders.services import create_split_order, mark_house_paid
from store.models import Category, House, Product


class SplitOrderTest(TestCase):
    def setUp(self):
        self.supermarket = House.objects.create(
            name='Supermarket House', code='SUPERMARKET',
            receipt_prefix='SUP', location_note='Retail Counter',
        )
        self.wholesale = House.objects.create(
            name='Wholesale House', code='WHOLESALE',
            receipt_prefix='WHL', location_note='Loading Bay',
        )
        sup_category = Category.objects.create(name='Retail', slug='retail')
        whl_category = Category.objects.create(name='Bulk', slug='bulk')
        self.sup_product = Product.objects.create(
            house=self.supermarket, category=sup_category, sku='SUP-1',
            name='Sugar', unit_label='2kg', buying_price='300', selling_price='350',
            current_stock=10,
        )
        self.whl_product = Product.objects.create(
            house=self.wholesale, category=whl_category, sku='WHL-1',
            name='Sugar Bale', unit_label='Bale', buying_price='3000', selling_price='3500',
            current_stock=5,
        )
        self.user = get_user_model().objects.create_user(
            username='owner', password='test', role='OWNER', is_staff=True,
        )

    def test_mixed_order_splits_and_deducts_stock(self):
        master = create_split_order(
            [
                {'product': self.sup_product, 'quantity': 2},
                {'product': self.whl_product, 'quantity': 1},
            ],
            'Test Customer', '254700000000', 'PICKUP', '', 'CASH',
        )
        self.assertEqual(master.house_orders.count(), 2)
        self.assertEqual(master.grand_total, 4200)
        for house_order in master.house_orders.all():
            mark_house_paid(house_order, self.user)
        self.sup_product.refresh_from_db()
        self.whl_product.refresh_from_db()
        self.assertEqual(self.sup_product.current_stock, 8)
        self.assertEqual(self.whl_product.current_stock, 4)
        master.refresh_from_db()
        self.assertEqual(master.payment_status, MasterOrder.PaymentStatus.PAID)
        self.assertEqual(StockMovement.objects.filter(movement_type='SALE_OUT').count(), 2)


class CheckoutPageTest(TestCase):
    def test_customer_can_choose_pickup_or_delivery(self):
        house = House.objects.create(
            name='Supermarket House',
            code='SUPERMARKET',
            receipt_prefix='SUP',
            location_note='Retail Counter',
        )
        category = Category.objects.create(name='Groceries', slug='groceries')
        product = Product.objects.create(
            house=house,
            category=category,
            sku='SUP-CHECKOUT',
            name='Checkout Sugar',
            unit_label='2kg',
            buying_price='300',
            selling_price='350',
            current_stock=4,
        )
        session = self.client.session
        session['cart'] = {str(product.pk): 1}
        session.save()

        response = self.client.get(reverse('checkout'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Pickup')
        self.assertContains(response, 'Awendo delivery')
        self.assertContains(response, 'Outside Awendo')
