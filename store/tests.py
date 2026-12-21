from io import BytesIO
from tempfile import TemporaryDirectory
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image

from .forms import CategoryForm, ProductForm
from .models import Category, House, Product, StoreSettings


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


class ParentFieldsRemovedTest(TestCase):
    def setUp(self):
        self.house = House.objects.create(
            name='Supermarket House',
            code='SUPERMARKET',
            receipt_prefix='SUP',
            location_note='Retail Counter',
        )
        self.category = Category.objects.create(name='Groceries', slug='flat-groceries')
        self.product = Product.objects.create(
            house=self.house,
            category=self.category,
            sku='CHILD-SKU',
            name='Child Product',
            unit_label='Each',
            image='products/child.jpg',
            buying_price='2.00',
            selling_price='3.00',
        )
        self.owner = get_user_model().objects.create_user(
            username='flat-product-owner',
            password='test-password',
            role='OWNER',
        )

    def test_product_form_has_no_parent_field(self):
        form = ProductForm()

        self.assertNotIn('parent', form.fields)

    def test_owner_product_edit_has_no_parent_section(self):
        self.client.force_login(self.owner)
        edit_url = reverse('product_edit', args=[self.product.pk])

        response = self.client.get(edit_url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Parent product')

    def test_staff_product_edit_has_no_parent_section(self):
        staff = get_user_model().objects.create_user(
            username='flat-product-staff',
            password='test-password',
            role='SUPERMARKET_HEAD',
            assigned_house=self.house,
        )
        self.client.force_login(staff)

        response = self.client.get(reverse('product_edit', args=[self.product.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Parent product')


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

    def test_hero_search_finds_products_by_name_or_code(self):
        response = self.client.get(reverse('storefront'), {'q': 'SUP-IN'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['products']), [self.in_stock])
        self.assertContains(response, 'value="SUP-IN"')

    def test_homepage_keeps_hero_and_places_category_banners_under_it(self):
        response = self.client.get(reverse('storefront'))
        content = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertLess(content.index('Your everyday shop.'), content.index('Shop by category'))
        self.assertLess(content.index('Shop by category'), content.index('Choose your house'))
        self.assertContains(response, reverse('category_detail', args=[self.groceries.slug]))

    def test_homepage_shows_every_enabled_category_even_without_active_products(self):
        empty_category = Category.objects.create(
            name='Seasonal gifts',
            slug='seasonal-gifts',
            show_on_homepage=True,
        )
        hidden_category = Category.objects.create(
            name='Private stock',
            slug='private-stock',
            show_on_homepage=False,
        )

        response = self.client.get(reverse('storefront'))

        self.assertIn(empty_category, response.context['banner_categories'])
        self.assertNotIn(hidden_category, response.context['banner_categories'])
        self.assertContains(response, empty_category.name)
        self.assertNotContains(response, hidden_category.name)

    def test_category_page_shows_only_products_in_that_category(self):
        sugar = Category.objects.create(
            name='Sugar',
            slug='sugar',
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
        })
        self.assertContains(response, 'Browse categories')
        self.assertNotContains(response, wholesale_sugar.name)
        self.assertEqual(
            list(
                self.client.get(reverse('category_detail', args=[sugar.slug])).context['products']
            ),
            [wholesale_sugar],
        )

    def test_product_detail_page_opens_from_product_link(self):
        response = self.client.get(reverse('product_detail', args=[self.in_stock.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.in_stock.name)
        self.assertContains(response, 'KES 350')

    def test_owner_dashboard_links_to_custom_management_pages(self):
        owner = get_user_model().objects.create_superuser(
            username='catalog-owner',
            email='owner@example.com',
            password='test-password',
            role='OWNER',
        )
        self.client.force_login(owner)

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('category_list'))
        self.assertContains(response, reverse('owner_administration'))
        self.assertNotContains(response, '/admin/')


class OwnerCategoryManagementTest(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(
            username='category-owner',
            password='test-password',
            role='OWNER',
        )
        self.client.force_login(self.owner)

    def test_owner_can_create_edit_and_delete_categories(self):
        response = self.client.post(reverse('category_create'), {
            'name': 'Footwear',
            'slug': 'footwear',
            'description': 'Shoes for every customer.',
            'display_order': 2,
            'show_on_homepage': 'on',
        })
        self.assertRedirects(response, reverse('category_list'))
        category = Category.objects.get(slug='footwear')

        response = self.client.post(reverse('category_edit', args=[category.pk]), {
            'name': 'Footwear',
            'slug': 'footwear',
            'description': 'Updated description.',
            'display_order': 3,
            'show_on_homepage': 'on',
        })
        self.assertRedirects(response, reverse('category_list'))
        category.refresh_from_db()
        self.assertEqual(category.description, 'Updated description.')

        response = self.client.post(reverse('category_delete', args=[category.pk]))
        self.assertRedirects(response, reverse('category_list'))

    def test_category_form_has_no_parent_field(self):
        form = CategoryForm()

        self.assertNotIn('parent', form.fields)


class OwnerStoreSettingsTest(TestCase):
    def setUp(self):
        self.media_dir = TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.media_dir.name)
        self.media_override.enable()
        self.addCleanup(self.media_dir.cleanup)
        self.addCleanup(self.media_override.disable)
        self.owner = get_user_model().objects.create_user(
            username='settings-owner',
            password='test-password',
            role='OWNER',
        )
        self.client.force_login(self.owner)

    def test_owner_can_update_shop_details_and_storefront_promotion(self):
        image_buffer = BytesIO()
        Image.new('RGB', (1, 1), color='red').save(image_buffer, format='PNG')
        image_data = image_buffer.getvalue()
        response = self.client.post(reverse('store_settings'), {
            'shop_name': 'New Year Market',
            'primary_phone': '+254700123456',
            'secondary_phone': '',
            'contact_email': 'hello@example.com',
            'location': 'Awendo town centre',
            'promo_kicker': 'Holiday offer',
            'promo_title': 'Merry Christmas!',
            'promo_description': 'Save on selected household goods.',
            'hero_background': SimpleUploadedFile(
                'hero.png', image_data, content_type='image/png',
            ),
            'favicon': SimpleUploadedFile(
                'favicon.png', image_data, content_type='image/png',
            ),
            'promo_image_primary': SimpleUploadedFile(
                'promotion.png', image_data, content_type='image/png',
            ),
        })

        self.assertRedirects(response, reverse('store_settings'))
        storefront = self.client.get(reverse('storefront'))
        settings = StoreSettings.objects.get()

        self.assertContains(storefront, 'New Year Market')
        self.assertContains(storefront, 'mailto:hello@example.com')
        self.assertContains(storefront, 'Awendo town centre')
        self.assertContains(storefront, 'Merry Christmas!')
        self.assertContains(storefront, 'Holiday offer')
        self.assertContains(storefront, settings.hero_background.url)
        self.assertContains(storefront, f'<link rel="icon" href="{settings.favicon.url}">')
        self.assertContains(storefront, settings.promo_image_primary.url)

    def test_non_owner_cannot_access_store_settings(self):
        staff = get_user_model().objects.create_user(
            username='settings-staff',
            password='test-password',
            role='SUPERMARKET_HEAD',
        )
        self.client.force_login(staff)

        response = self.client.get(reverse('store_settings'))

        self.assertEqual(response.status_code, 403)


class OwnerStockManagementTest(TestCase):
    def setUp(self):
        self.house = House.objects.create(
            name='Supermarket House',
            code='SUPERMARKET',
            receipt_prefix='SUP',
            location_note='Retail Counter',
        )
        self.category = Category.objects.create(name='Groceries', slug='stock-groceries')
        self.product = Product.objects.create(
            house=self.house,
            category=self.category,
            sku='SUP-STOCK-1',
            name='Stock Test Product',
            unit_label='Each',
            buying_price='10.00',
            selling_price='12.00',
            current_stock=5,
        )
        self.owner = get_user_model().objects.create_user(
            username='stock-owner',
            password='test-password',
            role='OWNER',
        )
        self.client.force_login(self.owner)

    def test_owner_without_house_selection_gets_a_house_picker(self):
        response = self.client.get(reverse('stock_movement'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Choose a house')
        self.assertContains(response, self.house.name)

    def test_owner_can_record_stock_for_selected_house(self):
        response = self.client.post(reverse('stock_movement'), {
            'house': self.house.code,
            'product': self.product.pk,
            'movement_type': 'STOCK_IN',
            'quantity': '4',
            'reference_note': 'Delivery',
        })

        self.assertRedirects(
            response,
            f"{reverse('stock_movement')}?house={self.house.code}",
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.current_stock, 9)


class StockExpiryDashboardTest(TestCase):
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
        self.category = Category.objects.create(name='Groceries', slug='expiry-groceries')
        self.expiring_product = Product.objects.create(
            house=self.house,
            category=self.category,
            sku='EXPIRING-SOON',
            name='Expiring Soon Product',
            unit_label='Each',
            buying_price='10.00',
            selling_price='12.00',
            current_stock=5,
            expiry_date=timezone.localdate() + timedelta(days=2),
        )
        self.expired_product = Product.objects.create(
            house=self.house,
            category=self.category,
            sku='EXPIRED-ITEM',
            name='Expired Product',
            unit_label='Each',
            buying_price='10.00',
            selling_price='12.00',
            current_stock=2,
            expiry_date=timezone.localdate() - timedelta(days=1),
        )
        Product.objects.create(
            house=self.other_house,
            category=self.category,
            sku='OTHER-HOUSE-EXPIRY',
            name='Other House Expiring Product',
            unit_label='Each',
            buying_price='10.00',
            selling_price='12.00',
            current_stock=1,
            expiry_date=timezone.localdate() + timedelta(days=2),
        )
        self.owner = get_user_model().objects.create_user(
            username='expiry-owner',
            password='test-password',
            role='OWNER',
        )
        self.head = get_user_model().objects.create_user(
            username='expiry-head',
            password='test-password',
            role='SUPERMARKET_HEAD',
            assigned_house=self.house,
        )

    def test_expiry_cards_link_to_products_in_the_selected_house(self):
        self.client.force_login(self.head)

        dashboard = self.client.get(reverse('dashboard'))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, 'Expiring within 3 days')
        self.assertNotContains(dashboard, 'Profit')

        response = self.client.get(reverse('expiry_list'), {'period': 'urgent'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['products']), [self.expiring_product])

    def test_expired_products_list_contains_only_expired_stock(self):
        self.client.force_login(self.head)

        response = self.client.get(reverse('expiry_list'), {'period': 'expired'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['products']), [self.expired_product])

    def test_owner_dashboard_shows_available_stock_and_profit(self):
        self.client.force_login(self.owner)

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Available Stock')
        self.assertContains(response, "Today's Profit")
        self.assertContains(response, "This Month's Profit")
        self.assertEqual(response.context['available_stock'], 8)


class DemoSeedSecurityTest(TestCase):
    def test_demo_seed_is_disabled_when_debug_is_off(self):
        with override_settings(DEBUG=False):
            with self.assertRaises(CommandError):
                call_command('seed_demo')

    def test_demo_seed_preserves_owner_password_and_disables_django_admin_access(self):
        owner = get_user_model().objects.create_superuser(
            username='owner',
            email='owner@example.com',
            password='private-owner-password',
            role='OWNER',
        )

        with override_settings(DEBUG=True):
            call_command('seed_demo', verbosity=0)

        owner.refresh_from_db()
        self.assertTrue(owner.check_password('private-owner-password'))
        self.assertFalse(owner.is_staff)
        self.assertFalse(owner.is_superuser)
        for username in ('supermarket_head', 'wholesale_head'):
            staff = get_user_model().objects.get(username=username)
            self.assertFalse(staff.has_usable_password())
