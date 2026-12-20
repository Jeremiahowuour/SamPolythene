from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from inventory.models import StockMovement
from orders.models import CustomerComplaint, HouseOrder, MasterOrder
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


class OrderQueueAndComplaintTest(TestCase):
    def setUp(self):
        self.house = House.objects.create(
            name='Supermarket House',
            code='SUPERMARKET',
            receipt_prefix='SUP',
            location_note='Retail Counter',
        )
        self.category = Category.objects.create(name='Groceries', slug='queue-groceries')
        self.product = Product.objects.create(
            house=self.house,
            category=self.category,
            sku='QUEUE-SUGAR',
            name='Queue Sugar',
            unit_label='2kg',
            buying_price='300',
            selling_price='350',
            current_stock=8,
        )
        self.head = get_user_model().objects.create_user(
            username='queue-head',
            password='test',
            role='SUPERMARKET_HEAD',
            assigned_house=self.house,
        )
        self.owner = get_user_model().objects.create_user(
            username='queue-owner',
            password='test',
            role='OWNER',
        )

    def create_order(self, payment_method='CASH'):
        master = create_split_order(
            [{'product': self.product, 'quantity': 2}],
            'Customer One',
            '254712345678',
            'PICKUP',
            '',
            payment_method,
        )
        return master.house_orders.get()

    def test_staff_dashboard_shows_pending_orders_without_profit(self):
        house_order = self.create_order()
        self.client.force_login(self.head)

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Orders awaiting approval')
        self.assertContains(response, house_order.house_receipt_number)
        self.assertContains(response, "Today's Sales")
        self.assertContains(response, "This Month's Sales")
        self.assertNotContains(response, 'Profit')

    def test_notification_poll_returns_new_order_and_scopes_to_assigned_house(self):
        house_order = self.create_order()
        self.client.force_login(self.head)

        response = self.client.get(reverse('dashboard_notifications'))

        self.assertEqual(response.status_code, 200)
        self.assertIn(house_order.house_receipt_number, response.json()['html'])
        self.assertIn('Confirm cash &amp; accept', response.json()['html'])

    def test_head_can_confirm_cash_and_accept_order_for_preparation(self):
        house_order = self.create_order()
        self.client.force_login(self.head)

        response = self.client.post(
            reverse('accept_house_order', args=[house_order.house_receipt_number])
        )

        self.assertRedirects(response, reverse('dashboard'))
        house_order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertTrue(house_order.paid)
        self.assertEqual(house_order.fulfillment_status, HouseOrder.FulfillmentStatus.PACKING)
        self.assertEqual(self.product.current_stock, 6)

    def test_staff_cannot_accept_an_order_for_another_house(self):
        other_house = House.objects.create(
            name='Wholesale House',
            code='WHOLESALE',
            receipt_prefix='WHL',
            location_note='Loading Bay',
        )
        other_category = Category.objects.create(name='Bulk', slug='queue-bulk')
        other_product = Product.objects.create(
            house=other_house,
            category=other_category,
            sku='OTHER-QUEUE',
            name='Other House Product',
            unit_label='Each',
            buying_price='10',
            selling_price='12',
            current_stock=5,
        )
        other_order = create_split_order(
            [{'product': other_product, 'quantity': 1}],
            'Other Customer',
            '254700000000',
            'PICKUP',
            '',
            'CASH',
        ).house_orders.get()
        self.client.force_login(self.head)

        response = self.client.post(
            reverse('accept_house_order', args=[other_order.house_receipt_number])
        )

        self.assertEqual(response.status_code, 403)
        other_order.refresh_from_db()
        self.assertFalse(other_order.paid)
        self.assertEqual(other_order.fulfillment_status, HouseOrder.FulfillmentStatus.NEW)

    def test_customer_can_complain_after_phone_verification(self):
        house_order = self.create_order()
        master = house_order.master_order

        response = self.client.post(
            reverse('create_order_complaint', args=[master.master_order_number]),
            {
                'customer_phone': '0712 345 678',
                'message': 'My order has taken too long to prepare.',
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('order_confirmation', args=[master.master_order_number])}?complaint=submitted",
        )
        self.assertEqual(CustomerComplaint.objects.count(), 1)

    def test_customer_cannot_complain_on_an_order_with_another_phone(self):
        house_order = self.create_order()

        response = self.client.post(
            reverse('create_order_complaint', args=[house_order.master_order.master_order_number]),
            {
                'customer_phone': '07000000000',
                'message': 'My order has taken too long to prepare.',
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(CustomerComplaint.objects.count(), 0)

    def test_complaint_resolution_is_restricted_to_order_house_staff(self):
        house_order = self.create_order()
        complaint = CustomerComplaint.objects.create(
            master_order=house_order.master_order,
            message='Please update me about this order.',
        )
        self.client.force_login(self.head)

        response = self.client.post(reverse('resolve_complaint', args=[complaint.pk]))

        self.assertRedirects(response, reverse('dashboard'))
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, CustomerComplaint.Status.RESOLVED)


class CounterSaleTest(TestCase):
    def setUp(self):
        self.house = House.objects.create(
            name='Supermarket House',
            code='SUPERMARKET',
            receipt_prefix='SUP',
            location_note='Retail Counter',
        )
        self.other_house = House.objects.create(
            name='Wholesale House',
            code='WHOLESALE',
            receipt_prefix='WHL',
            location_note='Loading Bay',
        )
        self.category = Category.objects.create(name='Groceries', slug='pos-groceries')
        self.product = Product.objects.create(
            house=self.house,
            category=self.category,
            sku='POS-SUGAR',
            name='POS Sugar',
            unit_label='2kg',
            buying_price='300',
            selling_price='350',
            current_stock=5,
        )
        self.other_product = Product.objects.create(
            house=self.other_house,
            category=self.category,
            sku='POS-WHOLESALE',
            name='Wholesale Sugar',
            unit_label='Bale',
            buying_price='3000',
            selling_price='3500',
            current_stock=3,
        )
        self.head = get_user_model().objects.create_user(
            username='supermarket-head',
            password='test',
            role='SUPERMARKET_HEAD',
            assigned_house=self.house,
        )
        self.client.force_login(self.head)

    def test_staff_can_complete_cash_sale_and_stock_is_deducted(self):
        session = self.client.session
        session[f'pos_cart_{self.house.pk}'] = {str(self.product.pk): 2}
        session.save()

        response = self.client.post(reverse('pos'), {
            'action': 'complete',
            'customer_name': 'Walk-in customer',
        })

        house_order = HouseOrder.objects.get()
        self.assertRedirects(
            response,
            reverse('receipt', args=[house_order.house_receipt_number]),
        )
        master = house_order.master_order
        self.assertEqual(master.payment_method, MasterOrder.PaymentMethod.CASH)
        self.assertEqual(master.payment_status, MasterOrder.PaymentStatus.PAID)
        self.assertEqual(master.grand_total, 700)
        self.assertTrue(house_order.paid)
        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, 3)
        movement = StockMovement.objects.get()
        self.assertEqual(movement.recorded_by, self.head)
        self.assertEqual(movement.quantity, -2)

    def test_staff_cannot_sell_products_from_another_house(self):
        response = self.client.post(reverse('pos'), {
            'action': 'add',
            'product': self.other_product.pk,
            'quantity': 1,
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'unavailable in this house')
        self.assertFalse(HouseOrder.objects.exists())

    def test_owner_is_prompted_to_select_house_for_pos(self):
        owner = get_user_model().objects.create_user(
            username='pos-owner',
            password='test',
            role='OWNER',
        )
        self.client.force_login(owner)

        response = self.client.get(reverse('pos'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Choose a house to start selling')

    def test_staff_pos_uses_local_assets_without_external_cdn(self):
        response = self.client.get(reverse('pos'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '/static/css/pos.css')
        self.assertContains(response, '/static/js/pos.js')
        self.assertNotContains(response, 'cdn.tailwindcss.com')
        self.assertNotContains(response, 'unpkg.com')

    def test_staff_can_search_products_by_name_sku_or_unit(self):
        response = self.client.get(reverse('pos'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="pos-search"')
        self.assertContains(response, 'data-search="POS Sugar POS-SUGAR 2kg"')
        self.assertContains(response, 'Add')
