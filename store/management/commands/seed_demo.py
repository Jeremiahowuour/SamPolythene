from django.contrib.auth import get_user_model
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from store.models import Category, House, Product


class Command(BaseCommand):
    help = 'Create the two houses, demo staff accounts, categories, and products'

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('seed_demo is only available when DEBUG=True.')

        User = get_user_model()
        owner = User.objects.filter(username='owner').first()
        if owner is None:
            raise CommandError(
                'Create the owner first with "python manage.py createsuperuser --username owner", '
                'then run seed_demo. The command never assigns default passwords.'
            )

        owner.role = 'OWNER'
        owner.is_staff = False
        owner.is_superuser = False
        owner.is_active = True
        if owner.check_password('owner123'):
            owner.set_unusable_password()
            self.stdout.write(self.style.WARNING(
                'The old demo owner password was disabled. Set a new password with '
                '"python manage.py changepassword owner".'
            ))
        owner.save()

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
        for username, role, house in [
            ('supermarket_head', 'SUPERMARKET_HEAD', supermarket),
            ('wholesale_head', 'WHOLESALE_HEAD', wholesale),
        ]:
            user, created = User.objects.get_or_create(username=username, defaults={'role': role, 'assigned_house': house})
            if created or user.check_password('staff123'):
                user.set_unusable_password()
                user.save(update_fields=['password'])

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
            defaults={'name': 'Sugar', 'description': 'Sugar in retail packs and wholesale bales.'},
        )
        flour, _ = Category.objects.get_or_create(
            slug='flour',
            defaults={'name': 'Flour', 'description': 'Flour and baking essentials.'},
        )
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
