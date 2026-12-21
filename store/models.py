from django.db import models
from django.templatetags.static import static


class House(models.Model):
    class Code(models.TextChoices):
        SUPERMARKET = 'SUPERMARKET', 'Supermarket House'
        WHOLESALE = 'WHOLESALE', 'Wholesale House'

    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20, choices=Code.choices, unique=True)
    receipt_prefix = models.CharField(max_length=10)
    location_note = models.CharField(max_length=255)

    def __str__(self):
        return self.name


class StoreSettings(models.Model):
    shop_name = models.CharField(max_length=150, default='Sam Polythene')
    primary_phone = models.CharField(max_length=30, default='0714 382 801')
    secondary_phone = models.CharField(max_length=30, blank=True, default='0742 288 650')
    contact_email = models.EmailField(blank=True)
    location = models.CharField(
        max_length=255,
        default='Main Highway, opposite the Bus Park, Sare-Awendo, Kenya',
    )
    favicon = models.ImageField(upload_to='storefront/', blank=True)
    hero_background = models.ImageField(upload_to='storefront/', blank=True)
    promo_image_primary = models.ImageField(upload_to='storefront/', blank=True)
    promo_image_secondary = models.ImageField(upload_to='storefront/', blank=True)
    promo_kicker = models.CharField(max_length=80, default='One shop')
    promo_title = models.CharField(max_length=200, default='Two ways to shop.')
    promo_description = models.CharField(
        max_length=255,
        default='Retail packs to wholesale bales',
    )

    def __str__(self):
        return self.shop_name

    @classmethod
    def get_settings(cls):
        settings, _ = cls.objects.get_or_create(pk=1)
        return settings


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    banner_image = models.ImageField(upload_to='category_banners/', blank=True)
    display_order = models.PositiveIntegerField(default=0)
    show_on_homepage = models.BooleanField(default=True)
    house = models.ForeignKey(
        House, null=True, blank=True, on_delete=models.SET_NULL, related_name='legacy_categories'
    )

    class Meta:
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name

    @property
    def display_banner_url(self):
        if self.banner_image:
            return self.banner_image.url
        demo_images = {
            'groceries': 'products/demo-sugar.svg',
            'cooking-oil': 'products/demo-oil.svg',
            'polythene-bags': 'products/demo-polythene-carton.svg',
        }
        return static(demo_images.get(self.slug, 'products/product-placeholder.svg'))


class Product(models.Model):
    house = models.ForeignKey(House, on_delete=models.PROTECT, related_name='products')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='products')
    sku = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=200)
    unit_label = models.CharField(max_length=100)
    image = models.ImageField(upload_to='products/')
    buying_price = models.DecimalField(max_digits=12, decimal_places=2)
    selling_price = models.DecimalField(max_digits=12, decimal_places=2)
    current_stock = models.PositiveIntegerField(default=0)
    reorder_level = models.PositiveIntegerField(default=5)
    expiry_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def display_image_url(self):
        if self.image:
            return self.image.url
        demo_images = {
            'SUP-SUGAR-2KG': 'products/demo-sugar.svg',
            'SUP-FLOUR-2KG': 'products/demo-flour.svg',
            'SUP-POLY-PACK': 'products/demo-polythene.svg',
            'WHL-SUGAR-BALE': 'products/demo-sugar-bale.svg',
            'WHL-OIL-20L': 'products/demo-oil.svg',
            'WHL-POLY-CARTON': 'products/demo-polythene-carton.svg',
        }
        return static(demo_images.get(self.sku, 'products/product-placeholder.svg'))
