from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import F, Q, Sum
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone

from accounts.models import AuditLog
from inventory.models import StockMovement
from orders.models import CustomerComplaint, HouseOrder

from .models import Category, House, Product, StoreSettings
from .forms import CategoryForm, ProductForm, StorefrontFilterForm, StoreSettingsForm
from accounts.forms import StaffForm
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError


def storefront(request):
    filters = StorefrontFilterForm(request.GET or None)
    products = Product.objects.filter(is_active=True).select_related('house', 'category')
    products = _apply_catalog_filters(products, filters)
    banner_categories = Category.objects.filter(show_on_homepage=True)
    cart = request.session.get('cart', {})
    return render(request, 'store/storefront.html', {
        'products': products,
        'categories': filters.fields['category'].queryset,
        'banner_categories': banner_categories,
        'filters': filters,
        'filter_count': products.count(),
        'cart_count': sum(int(quantity) for quantity in cart.values()),
        'shop_settings': StoreSettings.get_settings(),
    })


def _categories_with_active_products(categories):
    active_category_ids = set(
        Product.objects.filter(is_active=True).values_list('category_id', flat=True)
    )
    return [category for category in categories if category.pk in active_category_ids]


def _apply_catalog_filters(products, filters):
    if not filters.is_bound or not filters.is_valid():
        return products.order_by('name')

    data = filters.cleaned_data
    if data['house']:
        products = products.filter(house__code=data['house'])
    if data['category']:
        products = products.filter(category=data['category'])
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
        category=category,
    ).select_related('house', 'category')
    products = _apply_category_page_filters(products, filters)
    return render(request, 'store/category_detail.html', {
        'category': category,
        'filters': filters,
        'products': products,
        'filter_count': products.count(),
        'categories': _categories_with_active_products(
            Category.objects.all()
        ),
        'breadcrumbs': [category],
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
    pending_orders = HouseOrder.objects.filter(
        fulfillment_status=HouseOrder.FulfillmentStatus.NEW
    ).select_related('house', 'master_order')
    if house:
        house_orders = house_orders.filter(house=house)
        pending_orders = pending_orders.filter(house=house)
    today_orders = house_orders.filter(paid_at__date=today)
    today_sales = today_orders.aggregate(value=Sum('house_revenue'))['value'] or Decimal('0')
    month_orders = house_orders.filter(paid_at__year=today.year, paid_at__month=today.month)
    month_sales = month_orders.aggregate(value=Sum('house_revenue'))['value'] or Decimal('0')
    today_profit = None
    month_profit = None
    if request.user.is_owner():
        today_profit = today_orders.aggregate(value=Sum('house_profit'))['value'] or Decimal('0')
        month_profit = month_orders.aggregate(value=Sum('house_profit'))['value'] or Decimal('0')
    stock_movements = StockMovement.objects.select_related('house', 'product', 'recorded_by')
    if house:
        stock_movements = stock_movements.filter(house=house)
    low_stock = Product.objects.filter(is_active=True, current_stock__lte=F('reorder_level'))
    if house:
        low_stock = low_stock.filter(house=house)
    complaints = _dashboard_complaints(house)
    expiring_soon = _expiry_products(today + timedelta(days=4), today + timedelta(days=7), house)
    expiring_urgent = _expiry_products(today, today + timedelta(days=3), house)
    expired_products = _expired_products(today, house)
    available_stock = None
    if request.user.is_owner():
        stock_products = Product.objects.all()
        if house:
            stock_products = stock_products.filter(house=house)
        available_stock = stock_products.aggregate(value=Sum('current_stock'))['value'] or 0
    notification_context = {
        'pending_orders': pending_orders.order_by('master_order__created_at', 'pk')[:50],
        'customer_complaints': complaints[:30],
    }
    return render(request, 'store/dashboard.html', {
        'house': house,
        'houses': House.objects.all(),
        'house_filter': house_filter,
        'today_sales': today_sales,
        'month_sales': month_sales,
        'today_profit': today_profit,
        'month_profit': month_profit,
        'house_orders': house_orders[:30],
        **notification_context,
        'notification_context': notification_context,
        'expiring_soon_count': expiring_soon.count(),
        'expiring_urgent_count': expiring_urgent.count(),
        'expired_count': expired_products.count(),
        'available_stock': available_stock,
        'stock_movements': stock_movements[:30],
        'low_stock': low_stock,
        'audit_logs': AuditLog.objects.select_related('user', 'house')[:30],
    })


def _dashboard_complaints(house):
    complaints = CustomerComplaint.objects.filter(
        status__in=[CustomerComplaint.Status.OPEN, CustomerComplaint.Status.IN_PROGRESS]
    ).select_related('master_order')
    if house:
        complaints = complaints.filter(
            master_order__house_orders__house=house
        ).distinct()
    return complaints.order_by('created_at')


def _expiry_products(start_date, end_date, house=None):
    products = Product.objects.filter(
        current_stock__gt=0,
        expiry_date__range=(start_date, end_date),
    ).select_related('house', 'category')
    if house:
        products = products.filter(house=house)
    return products


def _expired_products(today, house=None):
    products = Product.objects.filter(
        current_stock__gt=0,
        expiry_date__lt=today,
    ).select_related('house', 'category')
    if house:
        products = products.filter(house=house)
    return products


@login_required
def dashboard_notifications(request):
    house = get_access_house(request.user)
    house_filter = request.GET.get('house') if request.user.is_owner() else None
    if house_filter in ('SUPERMARKET', 'WHOLESALE'):
        house = House.objects.filter(code=house_filter).first()
    pending_orders = HouseOrder.objects.filter(
        fulfillment_status=HouseOrder.FulfillmentStatus.NEW
    ).select_related('house', 'master_order').order_by('master_order__created_at', 'pk')
    if house:
        pending_orders = pending_orders.filter(house=house)
    customer_complaints = _dashboard_complaints(house)
    context = {
        'pending_orders': pending_orders[:50],
        'customer_complaints': customer_complaints[:30],
    }
    return JsonResponse({
        'html': render_to_string(
            'store/partials/dashboard_notifications.html',
            context,
            request=request,
        ),
    })


@login_required
def expiry_list(request):
    today = timezone.localdate()
    house = get_access_house(request.user)
    if request.user.is_owner():
        house_code = request.GET.get('house')
        if house_code in ('SUPERMARKET', 'WHOLESALE'):
            house = House.objects.filter(code=house_code).first()
    expiry_filter = request.GET.get('period', 'urgent')
    if expiry_filter == 'week':
        products = _expiry_products(
            today + timedelta(days=4), today + timedelta(days=7), house
        )
        title = 'Products expiring in 4–7 days'
    elif expiry_filter == 'expired':
        products = _expired_products(today, house)
        title = 'Expired products still in stock'
    else:
        expiry_filter = 'urgent'
        products = _expiry_products(today, today + timedelta(days=3), house)
        title = 'Products expiring within 3 days'
    return render(request, 'store/expiry_list.html', {
        'products': products.order_by('expiry_date', 'name'),
        'title': title,
        'expiry_filter': expiry_filter,
        'house': house,
        'today': today,
    })


@login_required
def owner_administration(request):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    return render(request, 'store/owner_administration.html', {
        'category_count': Category.objects.count(),
        'product_count': Product.objects.count(),
        'staff_count': get_user_model().objects.exclude(role='OWNER').count(),
        'house_count': House.objects.count(),
    })


@login_required
def store_settings(request):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    settings = StoreSettings.get_settings()
    if request.method == 'POST':
        form = StoreSettingsForm(request.POST, request.FILES, instance=settings)
        if form.is_valid():
            form.save()
            AuditLog.objects.create(
                user=request.user,
                action='Store settings updated',
                new_value=settings.shop_name,
            )
            return redirect('store_settings')
    else:
        form = StoreSettingsForm(instance=settings)
    return render(request, 'store/store_settings.html', {
        'form': form,
        'shop_settings': settings,
    })


@login_required
def stock_movement(request):
    if request.user.is_owner():
        house_code = (
            request.POST.get('house') if request.method == 'POST'
            else request.GET.get('house')
        )
        house = House.objects.filter(code=house_code).first() if house_code else None
        if not house:
            return render(request, 'store/stock_movement.html', {
                'houses': House.objects.all(),
                'selection_error': (
                    'Choose a valid house to manage its stock.'
                    if house_code else ''
                ),
            })
    else:
        house = request.user.assigned_house
    if not house:
        return HttpResponseForbidden(
            'This staff account has no assigned house. Ask the owner to assign one.'
        )
    if not request.user.can_access_house(house):
        return HttpResponseForbidden()
    if request.method == 'POST':
        product = get_object_or_404(Product, id=request.POST.get('product'), house=house)
        movement_type = request.POST.get('movement_type')
        try:
            quantity = int(request.POST.get('quantity', ''))
        except (TypeError, ValueError):
            quantity = 0
        if movement_type not in {'STOCK_IN', 'MANUAL_OUT', 'ADJUSTMENT'} or quantity <= 0:
            return render(request, 'store/stock_movement.html', {
                'house': house,
                'products': Product.objects.filter(house=house),
                'movements': StockMovement.objects.filter(house=house).select_related(
                    'product', 'recorded_by'
                )[:30],
                'error': 'Choose a movement type and enter a quantity greater than zero.',
            }, status=400)
        reference_note = request.POST.get('reference_note', '')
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
        if request.user.is_owner():
            return redirect(f'{request.path}?house={house.code}')
        return redirect('stock_movement')
    return render(request, 'store/stock_movement.html', {
        'house': house,
        'products': Product.objects.filter(house=house),
        'movements': StockMovement.objects.filter(house=house).select_related('product', 'recorded_by')[:30],
    })


@login_required
def category_list(request):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    return render(request, 'store/category_list.html', {
        'categories': Category.objects.all(),
    })


@login_required
def category_create(request):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    if request.method == 'POST':
        form = CategoryForm(request.POST, request.FILES)
        if form.is_valid():
            category = form.save()
            AuditLog.objects.create(
                user=request.user, action='Category created',
                new_value=category.name,
            )
            return redirect('category_list')
    else:
        form = CategoryForm()
    return render(request, 'store/category_form.html', {
        'form': form, 'title': 'Add category',
    })


@login_required
def category_edit(request, category_id):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    category = get_object_or_404(Category, pk=category_id)
    if request.method == 'POST':
        old_name = category.name
        form = CategoryForm(request.POST, request.FILES, instance=category)
        if form.is_valid():
            updated = form.save()
            AuditLog.objects.create(
                user=request.user, action='Category updated',
                old_value=old_name, new_value=updated.name,
            )
            return redirect('category_list')
    else:
        form = CategoryForm(instance=category)
    return render(request, 'store/category_form.html', {
        'form': form, 'title': f'Edit {category.name}', 'category': category,
    })


@login_required
def category_delete(request, category_id):
    if not request.user.is_owner():
        return HttpResponseForbidden()
    category = get_object_or_404(Category, pk=category_id)
    if request.method == 'POST':
        name = category.name
        try:
            category.delete()
        except ProtectedError:
            return render(request, 'store/category_confirm_delete.html', {
                'category': category,
                'error': 'This category has products assigned to it. Move those products to another category before deleting it.',
            })
        AuditLog.objects.create(
            user=request.user, action='Category deleted', old_value=name,
        )
        return redirect('category_list')
    return render(request, 'store/category_confirm_delete.html', {
        'category': category,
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
        form = ProductForm(
            request.POST, request.FILES, allowed_house=house,
        )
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
        form = ProductForm(
            allowed_house=house,
        )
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
        form = ProductForm(
            request.POST, request.FILES, instance=product, allowed_house=house,
        )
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
        form = ProductForm(
            instance=product, allowed_house=house,
        )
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
