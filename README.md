# Sam Polythene ERP & POS

A Django dual-house ecommerce and POS system for Sam Polythene.

The customer storefront is designed for Sam Polythene's Supermarket and Wholesale houses. It supports product search, category browsing, house selection, price and stock-availability filters, sorting, product imagery, a mixed-house basket, and pickup/local/outside-Awendo fulfillment choices. Product categories are shared between the two houses and support nested categories. The owner can manage category names, descriptions, hierarchy, banner images, order, and homepage visibility in Django Admin.

## Setup

```powershell
& .\.venv\Scripts\python.exe -m pip install django django-htmx django-environ whitenoise pillow
& .\.venv\Scripts\python.exe manage.py migrate
& .\.venv\Scripts\python.exe manage.py seed_demo
& .\.venv\Scripts\python.exe manage.py runserver
```

Open `http://127.0.0.1:8000/`.

Demo accounts:
- Owner: `owner` / `owner123`
- Supermarket head: `supermarket_head` / `staff123`
- Wholesale head: `wholesale_head` / `staff123`

Copy `.env.example` to `.env` and add Daraja credentials for live M-Pesa STK Push.
