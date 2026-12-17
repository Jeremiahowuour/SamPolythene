from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from store.models import Category, House, Product


class Command(BaseCommand):
    help = 'Create the two houses, demo staff accounts, categories, and products'

    def handle(self, *args, **options):
        supermarket, _ = House.objects.get_or_create(
            code='SUPERMARKET',
            defaults={
                'name': 'Supermarket House',
                'receipt_prefix': 'SUP',
                'location_note': 'Main Building Retail Counter',
            },
        )
        wholesale, _ = House.objects.get_or_create(
            code='WHOLESALE',
            defaults={
                'name': 'Wholesale House',
                'receipt_prefix': 'WHL',
                'location_note': 'Wholesale Depot Loading Bay',
            },
        )
        User = get_user_model()
        owner, _ = User.objects.get_or_create(username='owner', defaults={'role': 'OWNER'})
        owner.role = 'OWNER'
        owner.is_staff = True
        owner.is_superuser = True
        owner.is_active = True
        owner.set_password('owner123')
        owner.save()
        for username, role, house in [
            ('supermarket_head', 'SUPERMARKET_HEAD', supermarket),
            ('wholesale_head', 'WHOLESALE_HEAD', wholesale),
        ]:
            user, created = User.objects.get_or_create(username=username, defaults={'role': role, 'assigned_house': house})
            if created:
                user.set_password('staff123')
                user.save()

        groceries, _ = Category.objects.get_or_create(
            slug='groceries',
            defaults={
                'name': 'Groceries',
                'description': 'Everyday food cupboard essentials for home and business.',
                'display_order': 1,
            },
        )
        if not groceries.description:
            groceries.description = 'Everyday food cupboard essentials for home and business.'
            groceries.save(update_fields=['description'])
        sugar, _ = Category.objects.get_or_create(
            slug='sugar',
            defaults={'name': 'Sugar', 'parent': groceries, 'description': 'Sugar in retail packs and wholesale bales.'},
        )
        sugar.parent = groceries
        sugar.save(update_fields=['parent'])
        flour, _ = Category.objects.get_or_create(
            slug='flour',
            defaults={'name': 'Flour', 'parent': groceries, 'description': 'Flour and baking essentials.'},
        )
        flour.parent = groceries
        flour.save(update_fields=['parent'])
        cooking_oil, _ = Category.objects.get_or_create(
            slug='cooking-oil',
            defaults={
                'name': 'Cooking Oil',
                'description': 'Cooking oils for your kitchen, available in practical and bulk sizes.',
                'display_order': 2,
            },
        )
        polythene, _ = Category.objects.get_or_create(
            slug='polythene-bags',
            defaults={
                'name': 'Polythene & Packaging',
                'description': 'Bags and packaging supplies for everyday use or bulk orders.',
                'display_order': 3,
            },
        )
        for category in (groceries, cooking_oil, polythene):
            category.house = None
            category.show_on_homepage = True
            category.save(update_fields=['house', 'show_on_homepage'])

        demo_products = [
            (supermarket, sugar, 'SUP-SUGAR-2KG', 'Sugar 2kg Packet', '2kg Packet', '340', '315', 60),
            (supermarket, flour, 'SUP-FLOUR-2KG', 'Flour 2kg Packet', '2kg Packet', '210', '190', 45),
            (supermarket, polythene, 'SUP-POLY-PACK', 'Polythene Bag Pack', '1 Pack', '180', '150', 80),
            (wholesale, sugar, 'WHL-SUGAR-BALE', 'Mara Sugar Bale', '1 Bale - 12x2kg', '3600', '3360', 20),
            (wholesale, cooking_oil, 'WHL-OIL-20L', 'Cooking Oil 20L Jerrycan', '20L Jerrycan', '3850', '3400', 15),
            (wholesale, polythene, 'WHL-POLY-CARTON', 'Polythene Bags Carton', '1 Carton', '2400', '2100', 25),
        ]
        for house, category, sku, name, unit, selling, buying, stock in demo_products:
            Product.objects.update_or_create(
                sku=sku,
                defaults={
                    'house': house, 'category': category, 'name': name, 'unit_label': unit,
                    'selling_price': selling, 'buying_price': buying, 'current_stock': stock,
                    'reorder_level': 5, 'is_active': True,
                },
            )
        self.stdout.write(self.style.SUCCESS('Seeded Sam Polythene demo data'))
