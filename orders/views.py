import base64
import json
import os
from datetime import datetime
from urllib.request import Request, urlopen

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.contrib.auth import get_user_model

from store.models import Product

from .models import MasterOrder, HouseOrder, MpesaLog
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
    return render(request, 'orders/confirmation.html', {'master': master})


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
    house_order = get_object_or_404(HouseOrder, house_receipt_number=receipt_number)
    if not request.user.can_access_house(house_order.house):
        return HttpResponse('Forbidden', status=403)
    if request.method == 'POST':
        try:
            mark_house_paid(house_order, request.user)
        except ValueError as exc:
            return HttpResponse(str(exc), status=400)
        return redirect('receipt', receipt_number=receipt_number)
    return redirect('dashboard')


def receipt(request, receipt_number):
    house_order = get_object_or_404(HouseOrder, house_receipt_number=receipt_number)
    house_order.print_count += 1
    house_order.save(update_fields=['print_count'])
    return render(request, 'orders/receipt.html', {'house_order': house_order})
