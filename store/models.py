from django.core.exceptions import ValidationError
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


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    banner_image = models.ImageField(upload_to='category_banners/', blank=True)
    parent = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL, related_name='children'
    )
    display_order = models.PositiveIntegerField(default=0)
    show_on_homepage = models.BooleanField(default=True)
    house = models.ForeignKey(
        House, null=True, blank=True, on_delete=models.SET_NULL, related_name='legacy_categories'
    )

    class Meta:
        ordering = ['display_order', 'name']

    def __str__(self):
        if self.parent_id:
            return f'{self.parent.name} / {self.name}'
        return self.name

    def clean(self):
        super().clean()
        if self.parent_id == self.pk and self.pk:
            raise ValidationError({'parent': 'A category cannot be its own parent.'})
        ancestor = self.parent
        while ancestor:
            if self.pk and ancestor.pk == self.pk:
                raise ValidationError({'parent': 'A category cannot be nested under one of its descendants.'})
            ancestor = ancestor.parent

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
