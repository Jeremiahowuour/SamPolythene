# Sam Polythene ERP & POS

A Django dual-house ecommerce and POS system for Sam Polythene.

The customer storefront is designed for Sam Polythene's Supermarket and Wholesale houses. It supports product search, category browsing, house selection, price and stock-availability filters, sorting, product imagery, a mixed-house basket, and pickup/local/outside-Awendo fulfillment choices. Products are assigned to one flat category; there are no parent-product or parent-category fields. Enabled categories appear on the homepage even when they have no active products. The owner manages categories, products, staff, stock, and storefront/shop details from the custom dashboard; use **Owner Administration → Settings** to edit shop contacts and location, the hero background, and its promotional images and copy.

Staff heads can use **Sell** from their dashboard to record immediate cash counter sales. The sale creates a receipt, records the staff member, and deducts stock. Sales work without external internet when the Django app and database run on a computer at the shop and staff devices connect to that computer over the shop's local Wi-Fi/network.

The staff dashboard refreshes new order approvals and customer complaints every 15 seconds. Cash orders must be confirmed by staff before preparation; M-Pesa orders become available for acceptance after payment confirmation. Customers can submit a delay complaint from their order confirmation page by verifying the phone number used at checkout. Product expiry dates are recorded in product management; expiry dashboard cards only include products with stock remaining and a saved expiry date.

## Setup

Copy `.env.example` to `.env` and set `DJANGO_SECRET_KEY` to a unique random value before starting. Generate one with:

```powershell
& .\.venv\Scripts\python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

For local development only, set `DEBUG=True` in `.env`. With `DEBUG=True` and the example placeholder key, the app generates a temporary development key. Production defaults to `DEBUG=False` and fails to start if a real secret key is missing.

```powershell
& .\.venv\Scripts\python.exe -m pip install django django-htmx django-environ whitenoise pillow
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py createsuperuser --username owner
& .\.venv\Scripts\python.exe manage.py seed_demo
& .\.venv\Scripts\python.exe manage.py runserver
```

The development-only `seed_demo` command requires an existing owner account, preserves its password, removes Django superuser/staff privileges, and never assigns default passwords to demo staff. It is disabled when `DEBUG=False`. Set staff passwords through the owner dashboard before they sign in.

Open `http://127.0.0.1:8000/` in local development.

For a quick development test from other devices on an isolated shop network, set `DEBUG=True` and include the shop computer's local IP in `ALLOWED_HOSTS`, then run:

```powershell
& .\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
```

This HTTP development setup is not suitable for real staff credentials or production use. Production must use HTTPS (including on a private shop network), a production WSGI server/reverse proxy, a unique secret key, `DEBUG=False`, and correct `ALLOWED_HOSTS`. The secure-cookie, HTTPS-redirect, and HSTS settings default on when `DEBUG=False`; only disable them when a trusted TLS-terminating proxy handles HTTPS correctly.

Staff devices can open the system over the shop network when the shop server is running; external internet is not required for local counter sales. A device with no connection to the local server cannot save sales.

Add Daraja credentials to `.env` for M-Pesa STK Push. Never commit `.env` or share production credentials.
