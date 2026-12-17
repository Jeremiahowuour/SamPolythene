from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model

from .forms import ProductForm
from .models import Category, House, Product


class ProductImageTest(TestCase):
    def setUp(self):
        self.house = House.objects.create(
            name='Supermarket House',
            code='SUPERMARKET',
            receipt_prefix='SUP',
            location_note='Retail Counter',
        )
        self.category = Category.objects.create(
            name='Groceries',
            slug='groceries',
        )

    def test_new_products_require_an_image(self):
        form = ProductForm(data={
            'house': self.house.pk,
            'category': self.category.pk,
            'sku': 'SUP-NEW-1',
            'name': 'New Product',
            'unit_label': 'Each',
            'buying_price': '10.00',
            'selling_price': '12.00',
            'current_stock': '5',
            'reorder_level': '1',
            'is_active': 'on',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('image', form.errors)

    def test_products_without_uploaded_image_have_a_visual_fallback(self):
        product = Product.objects.create(
            house=self.house,
            category=self.category,
            sku='SUP-NEW-2',
            name='Another Product',
            unit_label='Each',
            buying_price='10.00',
            selling_price='12.00',
            current_stock=5,
        )

        self.assertTrue(product.display_image_url.endswith('products/product-placeholder.svg'))


class StorefrontFilterTest(TestCase):
    def setUp(self):
        self.supermarket = House.objects.create(
            name='Supermarket House',
            code='SUPERMARKET',
            receipt_prefix='SUP',
            location_note='Retail Counter',
        )
        self.wholesale = House.objects.create(
            name='Wholesale House',
            code='WHOLESALE',
            receipt_prefix='WHL',
            location_note='Loading Bay',
        )
        self.groceries = Category.objects.create(
            name='Groceries',
            slug='groceries',
            description='Everyday food cupboard essentials.',
        )
        self.bulk = Category.objects.create(
            name='Bulk goods',
            slug='bulk-goods',
        )
        self.in_stock = Product.objects.create(
            house=self.supermarket,
            category=self.groceries,
            sku='SUP-IN',
            name='In-stock Sugar',
            unit_label='2kg',
            buying_price='300',
            selling_price='350',
            current_stock=4,
        )
        self.out_of_stock = Product.objects.create(
            house=self.supermarket,
            category=self.groceries,
            sku='SUP-OUT',
            name='Out-of-stock Flour',
            unit_label='2kg',
            buying_price='180',
            selling_price='220',
            current_stock=0,
        )
        Product.objects.create(
            house=self.wholesale,
            category=self.bulk,
            sku='WHL-IN',
            name='Wholesale Sugar',
            unit_label='Bale',
            buying_price='3000',
            selling_price='3500',
            current_stock=3,
        )

    def test_house_category_price_and_availability_filters_work_together(self):
        response = self.client.get(reverse('storefront'), {
            'house': 'SUPERMARKET',
            'category': self.groceries.pk,
            'min_price': '300',
            'max_price': '400',
            'availability': 'in_stock',
            'sort_by': 'price_low',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['products']), [self.in_stock])

    def test_customer_can_filter_out_of_stock_products(self):
        response = self.client.get(reverse('storefront'), {
            'house': 'SUPERMARKET',
            'availability': 'out_of_stock',
        })

        self.assertEqual(list(response.context['products']), [self.out_of_stock])

    def test_homepage_keeps_hero_and_places_category_banners_under_it(self):
        response = self.client.get(reverse('storefront'))
        content = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertLess(content.index('Your everyday shop.'), content.index('Shop by category'))
        self.assertLess(content.index('Shop by category'), content.index('Choose your house'))
        self.assertContains(response, reverse('category_detail', args=[self.groceries.slug]))

    def test_category_page_includes_products_from_both_houses_and_children(self):
        sugar = Category.objects.create(
            name='Sugar',
            slug='sugar',
            parent=self.groceries,
            description='Sugar in retail packs and wholesale bales.',
        )
        wholesale_sugar = Product.objects.create(
            house=self.wholesale,
            category=sugar,
            sku='WHL-SUGAR-CHILD',
            name='Wholesale Sugar Bale',
            unit_label='Bale',
            buying_price='3000',
            selling_price='3500',
            current_stock=3,
        )

        response = self.client.get(reverse('category_detail', args=[self.groceries.slug]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context['products']), {
            self.in_stock,
            self.out_of_stock,
            wholesale_sugar,
        })
        self.assertContains(response, 'Browse categories')
        self.assertContains(response, 'KES 3500')

    def test_product_detail_page_opens_from_product_link(self):
        response = self.client.get(reverse('product_detail', args=[self.in_stock.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.in_stock.name)
        self.assertContains(response, 'KES 350')

    def test_owner_dashboard_links_directly_to_category_admin(self):
        owner = get_user_model().objects.create_superuser(
            username='catalog-owner',
            email='owner@example.com',
            password='test-password',
            role='OWNER',
        )
        self.client.force_login(owner)

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('admin:store_category_changelist'))
