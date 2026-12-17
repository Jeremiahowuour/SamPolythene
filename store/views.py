from decimal import Decimal

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import F, Q, Sum
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.models import AuditLog
from inventory.models import StockMovement
from orders.models import HouseOrder

from .models import Category, House, Product
from .forms import ProductForm, StorefrontFilterForm
from accounts.forms import StaffForm
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError


def storefront(request):
    filters = StorefrontFilterForm(request.GET or None)
    products = Product.objects.filter(is_active=True).select_related('house', 'category')
    products = _apply_catalog_filters(products, filters)
    banner_categories = _categories_with_active_products(
        Category.objects.filter(parent__isnull=True, show_on_homepage=True)
    )
    cart = request.session.get('cart', {})
    return render(request, 'store/storefront.html', {
        'products': products,
        'categories': filters.fields['category'].queryset,
        'banner_categories': banner_categories,
        'filters': filters,
        'filter_count': products.count(),
        'cart_count': sum(int(quantity) for quantity in cart.values()),
    })


def _category_tree_ids(category):
    category_ids = [category.pk]
    frontier = [category.pk]
    while frontier:
        frontier = list(Category.objects.filter(parent_id__in=frontier).values_list('id', flat=True))
        category_ids.extend(frontier)
    return category_ids


def _categories_with_active_products(categories):
    active_category_ids = set(
        Product.objects.filter(is_active=True).values_list('category_id', flat=True)
    )
    return [
        category for category in categories
        if active_category_ids.intersection(_category_tree_ids(category))
    ]


def _apply_catalog_filters(products, filters):
    if not filters.is_bound or not filters.is_valid():
        return products.order_by('name')

    data = filters.cleaned_data
    if data['house']:
        products = products.filter(house__code=data['house'])
    if data['category']:
        products = products.filter(category_id__in=_category_tree_ids(data['category']))
    if data['q']:
        products = products.filter(Q(name__icontains=data['q']) | Q(sku__icontains=data['q']))
    if data['min_price'] is not None:
        products = products.filter(selling_price__gte=data['min_price'])
    if data['max_price'] is not None:
        products = products.filter(selling_price__lte=data['max_price'])
    if data['availability'] == 'in_stock':
        products = products.filter(current_stock__gt=0)
    elif data['availability'] == 'out_of_stock':
        products = products.filter(current_stock=0)
    sort_fields = {
        'price_low': 'selling_price',
        'price_high': '-selling_price',
        'name_az': 'name',
        'name': 'name',
    }
    return products.order_by(sort_fields[data['sort_by'] or 'name'])


def _apply_category_page_filters(products, filters):
    if not filters.is_bound or not filters.is_valid():
        return products.order_by('name')
    data = filters.cleaned_data
    if data['house']:
        products = products.filter(house__code=data['house'])
    if data['q']:
        products = products.filter(Q(name__icontains=data['q']) | Q(sku__icontains=data['q']))
    if data['min_price'] is not None:
        products = products.filter(selling_price__gte=data['min_price'])
    if data['max_price'] is not None:
        products = products.filter(selling_price__lte=data['max_price'])
    if data['availability'] == 'in_stock':
        products = products.filter(current_stock__gt=0)
    elif data['availability'] == 'out_of_stock':
        products = products.filter(current_stock=0)
    sort_fields = {
        'price_low': 'selling_price',
        'price_high': '-selling_price',
        'name_az': 'name',
        'name': 'name',
    }
    return products.order_by(sort_fields[data['sort_by'] or 'name'])


def category_detail(request, slug):
    category = get_object_or_404(Category, slug=slug)
    filters = StorefrontFilterForm(request.GET or None)
    products = Product.objects.filter(
        is_active=True,
        category_id__in=_category_tree_ids(category),
    ).select_related('house', 'category')
    products = _apply_category_page_filters(products, filters)
    breadcrumbs = []
    ancestor = category
    while ancestor:
        breadcrumbs.append(ancestor)
        ancestor = ancestor.parent
    breadcrumbs.reverse()
    return render(request, 'store/category_detail.html', {
        'category': category,
        'filters': filters,
        'products': products,
        'filter_count': products.count(),
        'root_categories': _categories_with_active_products(
            Category.objects.filter(parent__isnull=True).prefetch_related('children')
        ),
        'breadcrumbs': breadcrumbs,
    })


def product_detail(request, product_id):
    product = get_object_or_404(
        Product.objects.select_related('house', 'category'),
        id=product_id,
        is_active=True,
    )
    other_house_prices = Product.objects.filter(
        category=product.category,
        is_active=True,
    ).exclude(pk=product.pk).select_related('house').order_by('house__name', 'selling_price')
    return render(request, 'store/product_detail.html', {
        'product': product,
        'other_house_prices': other_house_prices,
    })


def add_to_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id, is_active=True)
    if product.current_stock < 1:
        return redirect('storefront')
    cart = request.session.get('cart', {})
    key = str(product_id)
    quantity = min(int(cart.get(key, 0)) + 1, product.current_stock)
    cart[key] = quantity
    request.session['cart'] = cart
    return redirect(request.META.get('HTTP_REFERER', 'storefront'))


def update_cart(request, product_id):
    if request.method != 'POST':
        return redirect('cart')
    product = get_object_or_404(Product, id=product_id)
    quantity = max(0, min(int(request.POST.get('quantity', 0)), product.current_stock))
    cart = request.session.get('cart', {})
    if quantity:
        cart[str(product_id)] = quantity
    else:
        cart.pop(str(product_id), None)
    request.session['cart'] = cart
    return redirect('cart')


def remove_from_cart(request, product_id):
    cart = request.session.get('cart', {})
    cart.pop(str(product_id), None)
    request.session['cart'] = cart
    return redirect('cart')


def cart(request):
    cart_data = request.session.get('cart', {})
    products = Product.objects.filter(id__in=[int(key) for key in cart_data]).select_related('house')
    items = []
    total = Decimal('0')
    for product in products:
        quantity = int(cart_data[str(product.id)])
        line_total = product.selling_price * quantity
        total += line_total
        items.append({'product': product, 'quantity': quantity, 'line_total': line_total})
    return render(request, 'store/cart.html', {'items': items, 'total': total})


def get_access_house(user):
    return None if user.is_owner() else user.assigned_house


@login_required
def dashboard(request):
    house = get_access_house(request.user)
    house_filter = request.GET.get('house') if request.user.is_owner() else None
    if house_filter in ('SUPERMARKET', 'WHOLESALE'):
        house = House.objects.filter(code=house_filter).first()
    today = timezone.localdate()
    house_orders = HouseOrder.objects.filter(paid=True).select_related('house', 'master_order')
    if house:
        house_orders = house_orders.filter(house=house)
    today_orders = house_orders.filter(paid_at__date=today)
    today_sales = today_orders.aggregate(value=Sum('house_revenue'))['value'] or Decimal('0')
    today_profit = today_orders.aggregate(value=Sum('house_profit'))['value'] or Decimal('0')
    month_profit = house_orders.filter(paid_at__year=today.year, paid_at__month=today.month).aggregate(
        value=Sum('house_profit')
    )['value'] or Decimal('0')
    stock_movements = StockMovement.objects.select_related('house', 'product', 'recorded_by')
    if house:
        stock_movements = stock_movements.filter(house=house)
    low_stock = Product.objects.filter(is_active=True, current_stock__lte=F('reorder_level'))
    if house:
        low_stock = low_stock.filter(house=house)
    return render(request, 'store/dashboard.html', {
        'house': house,
        'houses': House.objects.all(),
        'house_filter': house_filter,
        'today_sales': today_sales,
        'today_profit': today_profit,
        'month_profit': month_profit,
        'house_orders': house_orders[:30],
        'stock_movements': stock_movements[:30],
        'low_stock': low_stock,
        'audit_logs': AuditLog.objects.select_related('user', 'house')[:30],
    })


@login_required
def stock_movement(request):
    house = get_access_house(request.user)
    if house is None:
        house_id = request.GET.get('house')
        house = House.objects.filter(code=house_id).first() if house_id else None
    if not house:
        return HttpResponseForbidden('Select an assigned house.')
    if not request.user.can_access_house(house):
        return HttpResponseForbidden()
    if request.method == 'POST':
        product = get_object_or_404(Product, id=request.POST.get('product'), house=house)
        movement_type = request.POST.get('movement_type')
        quantity = int(request.POST.get('quantity', 0))
        reference_note = request.POST.get('reference_note', '')
        if quantity == 0:
            return redirect('stock_movement')
        old_stock = product.current_stock
        if movement_type == 'STOCK_IN':
            ledger_quantity = abs(quantity)
            product.current_stock += ledger_quantity
        elif movement_type == 'MANUAL_OUT':
            ledger_quantity = -abs(quantity)
            product.current_stock = max(0, product.current_stock - abs(quantity))
        else:
            ledger_quantity = quantity
            product.current_stock = abs(quantity)
        product.save(update_fields=['current_stock'])
        StockMovement.objects.create(
            house=house, product=product, movement_type=movement_type,
            quantity=ledger_quantity, unit_cost_snapshot=product.buying_price,
            reference_note=reference_note, recorded_by=request.user,
        )
        AuditLog.objects.create(
            user=request.user, house=house, action='Stock adjustment',
            old_value=str(old_stock), new_value=str(product.current_stock),
        )
        return redirect('stock_movement')
    return render(request, 'store/stock_movement.html', {
        'house': house,
        'products': Product.objects.filter(house=house),
        'movements': StockMovement.objects.filter(house=house).select_related('product', 'recorded_by')[:30],
    })


def login_view(request):
    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect('dashboard')
        error = 'Invalid username or password.'
    return render(request, 'store/login.html', {'error': error})


@login_required
def product_list(request):
    house = get_access_house(request.user)
    products = Product.objects.select_related('house', 'category')
    if house:
        products = products.filter(house=house)
    house_filter = request.GET.get('house') if request.user.is_owner() else None
    if house_filter in ('SUPERMARKET', 'WHOLESALE'):
        products = products.filter(house__code=house_filter)
    search = request.GET.get('q', '').strip()
    if search:
        products = products.filter(name__icontains=search) | products.filter(sku__icontains=search)
    return render(request, 'store/product_list.html', {
        'products': products,
        'houses': House.objects.all(),
        'house_filter': house_filter,
        'search': search,
    })


@login_required
def product_create(request):
    house = get_access_house(request.user)
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, allowed_house=house)
        if form.is_valid():
            product = form.save(commit=False)
            if house and product.house_id != house.id:
                return HttpResponseForbidden()
            product.save()
            AuditLog.objects.create(
                user=request.user, house=product.house, action='Product created',
                old_value='', new_value=f'{product.name} ({product.sku})',
            )
            return redirect('product_list')
    else:
        form = ProductForm(allowed_house=house)
        if house:
            form.initial['house'] = house
    return render(request, 'store/product_form.html', {
        'form': form, 'title': 'Add product',
    })


@login_required
def product_edit(request, product_id):
    house = get_access_house(request.user)
    product = get_object_or_404(Product, id=product_id)
    if house and product.house_id != house.id:
        return HttpResponseForbidden()
    old_value = (
        f'{product.name}|{product.sku}|buy={product.buying_price}|'
        f'sell={product.selling_price}|stock={product.current_stock}|active={product.is_active}'
    )
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product, allowed_house=house)
        if form.is_valid():
            updated = form.save(commit=False)
            if house and updated.house_id != house.id:
                return HttpResponseForbidden()
            updated.save()
            AuditLog.objects.create(
                user=request.user, house=updated.house, action='Product or price updated',
                old_value=old_value,
                new_value=(
                    f'{updated.name}|{updated.sku}|buy={updated.buying_price}|'
                    f'sell={updated.selling_price}|stock={updated.current_stock}|active={updated.is_active}'
                ),
            )
            return redirect('product_list')
    else:
        form = ProductForm(instance=product, allowed_house=house)
    return render(request, 'store/product_form.html', {
        'form': form, 'title': f'Edit {product.name}', 'product': product,
    })


@login_required
def product_delete(request, product_id):
    house = get_access_house(request.user)
    product = get_object_or_404(Product, id=product_id)
    if house and product.house_id != house.id:
        return HttpResponseForbidden()
    if request.method == 'POST':
        name = f'{product.name} ({product.sku})'
        deleted_house = product.house
        try:
            product.delete()
        except (IntegrityError, ProtectedError):
            return render(request, 'store/product_confirm_delete.html', {
                'product': product,
                'error': 'This product is linked to existing stock movements or orders and cannot be deleted.',
            })
        AuditLog.objects.create(
            user=request.user, house=deleted_house, action='Product deleted',
            old_value=name, new_value='',
        )
        return redirect('product_list')
    return render(request, 'store/product_confirm_delete.html', {'product': product})


@login_required
def staff_list(request):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    users = get_user_model().objects.exclude(pk=request.user.pk).select_related('assigned_house').order_by('username')
    return render(request, 'store/staff_list.html', {'staff': users})


@login_required
def staff_create(request):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = StaffForm(request.POST)
        if form.is_valid():
            user = form.save()
            AuditLog.objects.create(
                user=request.user, house=user.assigned_house,
                action='Staff account created', old_value='', new_value=user.username,
            )
            return redirect('staff_list')
    else:
        form = StaffForm()
    return render(request, 'store/staff_form.html', {'form': form, 'title': 'Add staff account'})


@login_required
def staff_edit(request, user_id):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    staff = get_object_or_404(get_user_model(), id=user_id)
    if request.method == 'POST':
        form = StaffForm(request.POST, instance=staff)
        if form.is_valid():
            updated = form.save()
            AuditLog.objects.create(
                user=request.user, house=updated.assigned_house,
                action='Staff account updated', old_value=staff.username, new_value=updated.username,
            )
            return redirect('staff_list')
    else:
        form = StaffForm(instance=staff)
    return render(request, 'store/staff_form.html', {'form': form, 'title': f'Edit {staff.username}', 'staff': staff})


@login_required
def staff_delete(request, user_id):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    staff = get_object_or_404(get_user_model(), id=user_id)
    if staff.pk == request.user.pk:
        return HttpResponseForbidden()
    if request.method == 'POST':
        username = staff.username
        house = staff.assigned_house
        try:
            staff.delete()
        except (IntegrityError, ProtectedError):
            return render(request, 'store/staff_confirm_delete.html', {
                'staff': staff, 'error': 'This account has historical records and cannot be deleted.',
            })
        AuditLog.objects.create(
            user=request.user, house=house, action='Staff account deleted',
            old_value=username, new_value='',
        )
        return redirect('staff_list')
    return render(request, 'store/staff_confirm_delete.html', {'staff': staff})


def logout_view(request):
    logout(request)
    return redirect('storefront')
