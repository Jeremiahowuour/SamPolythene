import base64
import json
import os
from datetime import datetime
from decimal import Decimal
from urllib.request import Request, urlopen

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.contrib.auth import get_user_model

from accounts.models import AuditLog
from store.models import House, Product

from .forms import CustomerComplaintForm
from .models import CustomerComplaint, MasterOrder, HouseOrder, MpesaLog
from .services import create_split_order, mark_house_paid


def checkout(request):
    cart_data = request.session.get('cart', {})
    if not cart_data:
        return redirect('cart')
    if request.method == 'POST':
        cart_items = []
        for product_id, quantity in cart_data.items():
            product = Product.objects.filter(id=int(product_id), is_active=True).first()
            quantity = int(quantity)
            if not product or quantity < 1:
                continue
            if product.current_stock < quantity:
                return render(request, 'store/cart.html', {
                    'items': [], 'total': 0, 'error': f'Insufficient stock for {product.name}'
                })
            cart_items.append({'product': product, 'quantity': quantity})
        if not cart_items:
            return redirect('cart')
        master = create_split_order(
            cart_items,
            request.POST.get('customer_name', '').strip(),
            request.POST.get('customer_phone', '').strip(),
            request.POST.get('fulfillment_zone', 'PICKUP'),
            request.POST.get('delivery_notes', '').strip(),
            request.POST.get('payment_method', 'CASH'),
        )
        request.session['cart'] = {}
        if master.payment_method == MasterOrder.PaymentMethod.MPESA_STK:
            response = initiate_stk(master)
            master.payment_status = MasterOrder.PaymentStatus.PENDING
            master.save(update_fields=['payment_status'])
        return redirect('order_confirmation', master_order_number=master.master_order_number)
    items = []
    total = 0
    from decimal import Decimal
    total = Decimal('0')
    for product_id, quantity in cart_data.items():
        product = Product.objects.filter(id=int(product_id)).first()
        if product:
            quantity = int(quantity)
            line_total = product.selling_price * quantity
            total += line_total
            items.append({'product': product, 'quantity': quantity, 'line_total': line_total})
    return render(request, 'orders/checkout.html', {'items': items, 'total': total})


@login_required
def pos(request):
    if request.user.is_owner():
        house_code = (
            request.POST.get('house') if request.method == 'POST'
            else request.GET.get('house')
        )
        house = House.objects.filter(code=house_code).first() if house_code else None
        if not house:
            return render(request, 'orders/pos.html', {
                'houses': House.objects.all(),
                'selection_error': (
                    'Choose a valid house before starting a sale.'
                    if house_code else ''
                ),
            })
    else:
        house = request.user.assigned_house
        if not house:
            return HttpResponse(
                'This staff account has no assigned house. Ask the owner to assign one.',
                status=403,
            )

    cart_key = f'pos_cart_{house.pk}'
    cart = request.session.get(cart_key, {})
    error = ''
    if request.method == 'POST':
        action = request.POST.get('action')
        product_id = request.POST.get('product')
        if action in {'add', 'update', 'remove'}:
            try:
                product_id = str(int(product_id))
            except (TypeError, ValueError):
                error = 'Select a valid product.'
            else:
                product = Product.objects.filter(
                    pk=product_id, house=house, is_active=True
                ).first()
                if not product:
                    error = 'That product is unavailable in this house.'
                elif action == 'remove':
                    cart.pop(product_id, None)
                else:
                    try:
                        quantity = int(request.POST.get('quantity', ''))
                    except (TypeError, ValueError):
                        quantity = 0
                    if quantity < 1:
                        error = 'Enter a quantity greater than zero.'
                    elif quantity > product.current_stock:
                        error = f'Only {product.current_stock} of {product.name} are in stock.'
                    elif action == 'add':
                        new_quantity = int(cart.get(product_id, 0)) + quantity
                        if new_quantity > product.current_stock:
                            error = f'Only {product.current_stock} of {product.name} are in stock.'
                        else:
                            cart[product_id] = new_quantity
                    else:
                        cart[product_id] = quantity
            request.session[cart_key] = cart
            request.session.modified = True
        elif action == 'complete':
            items = []
            for item_id, item_quantity in cart.items():
                product = Product.objects.filter(
                    pk=item_id, house=house, is_active=True
                ).first()
                try:
                    quantity = int(item_quantity)
                except (TypeError, ValueError):
                    quantity = 0
                if not product or quantity < 1:
                    error = 'The sale basket contains an invalid product or quantity. Remove it and try again.'
                    break
                if quantity > product.current_stock:
                    error = f'Only {product.current_stock} of {product.name} are in stock.'
                    break
                items.append({'product': product, 'quantity': quantity})
            if not error and not items:
                error = 'Add at least one product before completing the sale.'
            if not error:
                customer_name = request.POST.get('customer_name', '').strip() or 'Walk-in customer'
                try:
                    with transaction.atomic():
                        master = create_split_order(
                            items, customer_name, '', 'PICKUP', '',
                            MasterOrder.PaymentMethod.CASH,
                        )
                        house_order = master.house_orders.get(house=house)
                        mark_house_paid(house_order, request.user)
                        AuditLog.objects.create(
                            user=request.user, house=house,
                            action='Counter sale completed',
                            new_value=f'{house_order.house_receipt_number} · KES {master.grand_total}',
                        )
                except ValueError as exc:
                    error = str(exc)
                else:
                    request.session[cart_key] = {}
                    request.session.modified = True
                    return redirect('receipt', receipt_number=house_order.house_receipt_number)
        else:
            error = 'Choose a valid sale action.'

    products = Product.objects.filter(
        house=house, is_active=True
    ).order_by('name')
    cart_items = []
    total = Decimal('0')
    for product_id, quantity in cart.items():
        product = products.filter(pk=product_id).first()
        if product:
            quantity = int(quantity)
            line_total = product.selling_price * quantity
            total += line_total
            cart_items.append({
                'product': product,
                'quantity': quantity,
                'line_total': line_total,
            })
    return render(request, 'orders/pos.html', {
        'house': house,
        'products': products,
        'cart_items': cart_items,
        'total': total,
        'error': error,
    })


def normalize_phone(phone):
    phone = ''.join(ch for ch in phone if ch.isdigit())
    if phone.startswith('0'):
        return '254' + phone[1:]
    if phone.startswith('7') or phone.startswith('1'):
        return '254' + phone
    return phone


def initiate_stk(master):
    consumer_key = os.getenv('MPESA_CONSUMER_KEY')
    consumer_secret = os.getenv('MPESA_CONSUMER_SECRET')
    shortcode = os.getenv('MPESA_SHORTCODE')
    passkey = os.getenv('MPESA_PASSKEY')
    if not all([consumer_key, consumer_secret, shortcode, passkey]):
        MpesaLog.objects.create(master_order=master, payload={'error': 'Daraja credentials are not configured'})
        return {'error': 'M-Pesa is not configured'}

    environment = os.getenv('MPESA_ENVIRONMENT', 'sandbox')
    base_url = 'https://sandbox.safaricom.co.ke' if environment == 'sandbox' else 'https://api.safaricom.co.ke'
    credential = base64.b64encode(f'{consumer_key}:{consumer_secret}'.encode()).decode()
    auth_request = Request(
        f'{base_url}/oauth/v1/generate?grant_type=client_credentials',
        headers={'Authorization': f'Basic {credential}'},
    )
    auth = json.loads(urlopen(auth_request, timeout=20).read())
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    password = base64.b64encode(f'{shortcode}{passkey}{timestamp}'.encode()).decode()
    payload = {
        'BusinessShortCode': shortcode,
        'Password': password,
        'Timestamp': timestamp,
        'TransactionType': os.getenv('MPESA_TRANSACTION_TYPE', 'CustomerBuyGoodsOnline'),
        'Amount': int(master.grand_total),
        'PartyA': normalize_phone(master.customer_phone),
        'PartyB': os.getenv('MPESA_TILL_NUMBER', shortcode),
        'PhoneNumber': normalize_phone(master.customer_phone),
        'CallBackURL': os.getenv('MPESA_CALLBACK_URL', 'https://example.com').rstrip('/') + '/orders/mpesa/callback/',
        'AccountReference': master.master_order_number,
        'TransactionDesc': 'Sam Polythene purchase',
    }
    request = Request(
        f'{base_url}/mpesa/stkpush/v1/processrequest',
        data=json.dumps(payload).encode(),
        headers={'Authorization': f"Bearer {auth['access_token']}", 'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        result = json.loads(urlopen(request, timeout=20).read())
        MpesaLog.objects.create(
            master_order=master,
            checkout_request_id=result.get('CheckoutRequestID', ''),
            merchant_request_id=result.get('MerchantRequestID', ''),
            payload=result,
        )
        return result
    except Exception as exc:
        MpesaLog.objects.create(master_order=master, payload={'error': str(exc)})
        return {'error': str(exc)}


def order_confirmation(request, master_order_number):
    master = get_object_or_404(MasterOrder, master_order_number=master_order_number)
    return render(request, 'orders/confirmation.html', {
        'master': master,
        'complaint_form': CustomerComplaintForm(),
        'complaint_submitted': request.GET.get('complaint') == 'submitted',
    })


def _normalized_phone(phone):
    digits = ''.join(character for character in phone if character.isdigit())
    if digits.startswith('0'):
        return '254' + digits[1:]
    if digits.startswith('7') or digits.startswith('1'):
        return '254' + digits
    return digits


def create_order_complaint(request, master_order_number):
    if request.method != 'POST':
        return redirect('order_confirmation', master_order_number=master_order_number)
    master = get_object_or_404(MasterOrder, master_order_number=master_order_number)
    form = CustomerComplaintForm(request.POST)
    if form.is_valid() and (
        _normalized_phone(form.cleaned_data['customer_phone'])
        == _normalized_phone(master.customer_phone)
    ):
        CustomerComplaint.objects.create(
            master_order=master,
            message=form.cleaned_data['message'].strip(),
        )
        return redirect(
            f"{reverse('order_confirmation', args=[master_order_number])}?complaint=submitted"
        )
    if form.is_valid():
        form.add_error('customer_phone', 'This phone number does not match the order.')
    return render(request, 'orders/confirmation.html', {
        'master': master,
        'complaint_form': form,
    }, status=400)


@csrf_exempt
def mpesa_callback(request):
    if request.method != 'POST':
        return JsonResponse({'ok': False})
    payload = json.loads(request.body or b'{}')
    callback = payload.get('Body', {}).get('stkCallback', {})
    request_id = callback.get('CheckoutRequestID', '')
    log = MpesaLog.objects.filter(checkout_request_id=request_id).select_related('master_order').first()
    if callback.get('ResultCode') == 0 and log and log.master_order:
        receipt = ''
        for item in callback.get('CallbackMetadata', {}).get('Item', []):
            if item.get('Name') == 'MpesaReceiptNumber':
                receipt = item.get('Value', '')
        log.receipt_number = receipt
        log.payload = payload
        log.save(update_fields=['receipt_number', 'payload'])
        master = log.master_order
        system_user = get_user_model().objects.filter(is_staff=True).first() or get_user_model().objects.first()
        for house_order in master.house_orders.all():
            if system_user:
                mark_house_paid(house_order, user=system_user, mpesa_receipt=receipt)
    elif log:
        log.payload = payload
        log.save(update_fields=['payload'])
        if log.master_order:
            log.master_order.payment_status = MasterOrder.PaymentStatus.FAILED
            log.master_order.save(update_fields=['payment_status'])
    return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Accepted'})


@login_required
def mark_cash_paid(request, receipt_number):
    if request.method != 'POST':
        return HttpResponse('Method not allowed', status=405)
    house_order = get_object_or_404(HouseOrder, house_receipt_number=receipt_number)
    if not request.user.can_access_house(house_order.house):
        return HttpResponseForbidden()
    if house_order.master_order.payment_method != MasterOrder.PaymentMethod.CASH:
        return HttpResponse('Only cash orders can be manually marked as paid.', status=400)
    try:
        mark_house_paid(house_order, request.user)
    except ValueError as exc:
        return HttpResponse(str(exc), status=400)
    return redirect('receipt', receipt_number=receipt_number)


@login_required
def accept_house_order(request, receipt_number):
    if request.method != 'POST':
        return HttpResponse('Method not allowed', status=405)
    house_order = get_object_or_404(
        HouseOrder.objects.select_related('house', 'master_order'),
        house_receipt_number=receipt_number,
    )
    if not request.user.can_access_house(house_order.house):
        return HttpResponseForbidden()
    with transaction.atomic():
        house_order = HouseOrder.objects.select_for_update().select_related(
            'master_order', 'house'
        ).get(pk=house_order.pk)
        if house_order.fulfillment_status != HouseOrder.FulfillmentStatus.NEW:
            return redirect('dashboard')
        if not house_order.paid:
            if house_order.master_order.payment_method != MasterOrder.PaymentMethod.CASH:
                return HttpResponse(
                    'This order is awaiting M-Pesa payment confirmation.', status=400
                )
            try:
                mark_house_paid(house_order, request.user)
            except ValueError as exc:
                return HttpResponse(str(exc), status=400)
        house_order.fulfillment_status = HouseOrder.FulfillmentStatus.PACKING
        house_order.save(update_fields=['fulfillment_status'])
        AuditLog.objects.create(
            user=request.user, house=house_order.house,
            action='Order accepted for preparation',
            new_value=house_order.house_receipt_number,
        )
    return redirect('dashboard')


@login_required
def resolve_complaint(request, complaint_id):
    if request.method != 'POST':
        return HttpResponse('Method not allowed', status=405)
    complaint = get_object_or_404(
        CustomerComplaint.objects.prefetch_related('master_order__house_orders'),
        pk=complaint_id,
    )
    if not request.user.is_owner() and not complaint.master_order.house_orders.filter(
        house=request.user.assigned_house
    ).exists():
        return HttpResponseForbidden()
    if complaint.status != CustomerComplaint.Status.RESOLVED:
        complaint.status = CustomerComplaint.Status.RESOLVED
        complaint.resolved_at = timezone.now()
        complaint.save(update_fields=['status', 'resolved_at'])
        AuditLog.objects.create(
            user=request.user,
            action='Customer complaint resolved',
            new_value=complaint.master_order.master_order_number,
        )
    return redirect('dashboard')


def receipt(request, receipt_number):
    house_order = get_object_or_404(HouseOrder, house_receipt_number=receipt_number)
    house_order.print_count += 1
    house_order.save(update_fields=['print_count'])
    return render(request, 'orders/receipt.html', {'house_order': house_order})
