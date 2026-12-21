from django import forms

from .models import Category, House, Product, StoreSettings


class StorefrontFilterForm(forms.Form):
    house = forms.ChoiceField(required=False)
    category = forms.ModelChoiceField(
        required=False,
        queryset=Category.objects.none(),
        empty_label='All categories',
    )
    q = forms.CharField(required=False, max_length=100, label='Search')
    min_price = forms.DecimalField(required=False, min_value=0, decimal_places=2)
    max_price = forms.DecimalField(required=False, min_value=0, decimal_places=2)
    availability = forms.ChoiceField(
        required=False,
        choices=[
            ('', 'All availability'),
            ('in_stock', 'In stock'),
            ('out_of_stock', 'Out of stock'),
        ],
    )
    sort_by = forms.ChoiceField(
        required=False,
        choices=[
            ('name', 'Recommended'),
            ('price_low', 'Price: low to high'),
            ('price_high', 'Price: high to low'),
            ('name_az', 'Name: A to Z'),
        ],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['q'].widget.attrs.update({'placeholder': 'Name or product code'})
        self.fields['min_price'].widget.attrs.update({'placeholder': 'Min', 'class': 'w-full rounded-xl border border-stone-200 px-3 py-2.5 text-sm focus:border-red-700 focus:outline-none'})
        self.fields['max_price'].widget.attrs.update({'placeholder': 'Max', 'class': 'w-full rounded-xl border border-stone-200 px-3 py-2.5 text-sm focus:border-red-700 focus:outline-none'})
        self.fields['house'].choices = [('', 'Both houses')] + list(
            House.objects.values_list('code', 'name')
        )
        category_ids = set(
            Product.objects.filter(is_active=True).values_list('category_id', flat=True)
        )
        self.fields['category'].queryset = Category.objects.filter(
            pk__in=category_ids
        ).order_by('display_order', 'name')
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'w-full rounded-xl border border-stone-200 bg-white px-3 py-2.5 text-sm focus:border-red-700 focus:outline-none')

    def clean(self):
        cleaned = super().clean()
        minimum = cleaned.get('min_price')
        maximum = cleaned.get('max_price')
        if minimum is not None and maximum is not None and minimum > maximum:
            raise forms.ValidationError('The minimum price must not exceed the maximum price.')
        return cleaned


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            'house', 'category', 'sku', 'name', 'unit_label', 'image',
            'buying_price', 'selling_price', 'current_stock', 'expiry_date',
            'reorder_level', 'is_active',
        ]

    def __init__(self, *args, allowed_house=None, **kwargs):
        super().__init__(*args, **kwargs)
        if allowed_house:
            self.fields['house'].queryset = type(allowed_house).objects.filter(pk=allowed_house.pk)
            self.fields['house'].initial = allowed_house
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'mt-1 w-full rounded border px-3 py-2')
        self.fields['expiry_date'].widget = forms.DateInput(
            attrs={'type': 'date', 'class': 'mt-1 w-full rounded border px-3 py-2'}
        )
        self.fields['expiry_date'].help_text = (
            'Optional. Set the expiry date for the currently recorded stock.'
        )
        self.fields['image'].required = not bool(self.instance and self.instance.image)
        self.fields['image'].widget.attrs.update({'accept': 'image/*'})


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = [
            'name', 'slug', 'description', 'banner_image',
            'display_order', 'show_on_homepage',
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'banner_image': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                'class', 'mt-1 w-full rounded-lg border border-stone-300 px-3 py-2'
            )
        self.fields['show_on_homepage'].widget.attrs['class'] = 'h-4 w-4'


class StoreSettingsForm(forms.ModelForm):
    class Meta:
        model = StoreSettings
        fields = [
            'shop_name', 'primary_phone', 'secondary_phone', 'contact_email',
            'location', 'favicon', 'hero_background', 'promo_image_primary',
            'promo_image_secondary', 'promo_kicker', 'promo_title',
            'promo_description',
        ]
        widgets = {
            'location': forms.TextInput(attrs={'class': 'mt-1 w-full rounded border px-3 py-2'}),
            'promo_description': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                'class', 'mt-1 w-full rounded border border-stone-300 px-3 py-2'
            )
        self.fields['favicon'].label = 'Favicon image'
        self.fields['favicon'].help_text = 'Upload a PNG or ICO image for the browser tab.'
        self.fields['favicon'].widget.attrs['accept'] = (
            '.png,.ico,image/png,image/x-icon'
        )
        for name in (
            'hero_background', 'promo_image_primary', 'promo_image_secondary',
        ):
            self.fields[name].widget.attrs['accept'] = 'image/*'

