from django.contrib import admin

from .models import Category, House, Product


@admin.register(House)
class HouseAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'receipt_prefix')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent', 'slug', 'display_order', 'show_on_homepage')
    list_filter = ('show_on_homepage', 'parent')
    search_fields = ('name', 'slug', 'description')
    prepopulated_fields = {'slug': ('name',)}
    fields = ('name', 'slug', 'description', 'banner_image', 'parent', 'display_order', 'show_on_homepage')


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'house', 'sku', 'selling_price', 'current_stock', 'is_active')
    list_filter = ('house', 'is_active')
