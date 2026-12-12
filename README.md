# uzpay

[![tests](https://github.com/hamidillomannopov-stack/uzpay/actions/workflows/tests.yml/badge.svg)](https://github.com/hamidillomannopov-stack/uzpay/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/hamidillomannopov-stack/uzpay/blob/main/LICENSE)

**Click and Payme for Python, done right.** Payment links and the merchant-side webhook
protocols for Uzbekistan's two main payment systems, with a ready Django integration.

## Why uzpay

- **Both providers, one API.** Click and Payme share the same `OrderHandler` and the same transaction
  table, so adding the second provider is three lines, not a second integration.
- **A protocol checker you can point at production.** `tools/payme_check.py` plays Payme and runs 32
  scenarios against any endpoint, written with uzpay or not.
- **Nothing to install.** The core is pure standard library.

## Features

- No dependencies in the core: works with Django, FastAPI, Flask or plain WSGI.
- Full protocol: Click Prepare/Complete with signature check; all six Payme Merchant API methods,
  including the 12-hour timeout, idempotent retries, cancellations and `GetStatement`.
- You write three small methods ("how much is this order", "it's paid", optionally "it's cancelled").
  uzpay keeps the transaction state machine.
- Tested: 31 unit tests plus a 32-scenario HTTP check of the Payme protocol.

[O'zbekcha qo'llanma pastda](#ozbekcha)

## Install

```bash
pip install uzpay            # core
pip install "uzpay[django]"  # with the Django app
```

## 1. Tell uzpay about your orders

```python
from uzpay import OrderHandler

class ShopOrders(OrderHandler):
    def get_amount(self, order_id):
        order = Order.objects.filter(pk=order_id).first()
        return order.total if order else None       # so'm; None = no such order

    def is_payable(self, order_id):
        return Order.objects.filter(pk=order_id, status="new").exists()

    def on_paid(self, order_id, tx):
        Order.objects.filter(pk=order_id).update(status="paid")

    def on_cancelled(self, order_id, tx):            # optional
        ...
```

## 2. Configure the providers

```python
from uzpay import Click, Payme
from uzpay.contrib.django.store import DjangoStore   # or MemoryStore / your own Store

click = Click(service_id=CLICK_SERVICE_ID, merchant_id=CLICK_MERCHANT_ID,
              secret_key=CLICK_SECRET_KEY, orders=ShopOrders(), store=DjangoStore())

payme = Payme(merchant_id=PAYME_MERCHANT_ID, key=PAYME_KEY,
              orders=ShopOrders(), store=DjangoStore(),
              test=False)                            # True -> test.paycom.uz
```

## 3. Send the customer to pay

```python
click.checkout_url(order.pk, order.total, return_url="https://shop.uz/thanks")
payme.checkout_url(order.pk, order.total, return_url="https://shop.uz/thanks", lang="uz")
```

Amounts are always in **so'm**. uzpay converts to tiyin for Payme.

## 4. Receive the webhooks

### Django

```python
# settings.py
INSTALLED_APPS += ["uzpay.contrib.django"]   # then: python manage.py migrate

# urls.py
from uzpay.contrib.django.views import click_view, payme_view

urlpatterns += [
    path("pay/click/", click_view(click)),   # set as both Prepare URL and Complete URL in Click
    path("pay/payme/", payme_view(payme)),   # set as the endpoint in the Payme cabinet
]
```

The views run inside `transaction.atomic()` and lock the transaction row, so parallel retries are safe.
Transactions show up in the `PaymentTransaction` model.

### Flask

```python
from flask import Flask
from uzpay.contrib.flask import click_view, payme_view

app = Flask(__name__)
app.add_url_rule("/pay/click/", view_func=click_view(click), methods=["POST"])
app.add_url_rule("/pay/payme/", view_func=payme_view(payme), methods=["POST"])
```

Install with `pip install "uzpay[flask]"`. Use a `Store` backed by your database (or `MemoryStore`
for tests); wrap `handle(...)` in your own transaction if you need row locking like the Django views.

### FastAPI (or anything else)

```python
@app.post("/pay/click")
async def click_hook(request: Request):
    return click.handle(dict(await request.form()))

@app.post("/pay/payme")
async def payme_hook(request: Request):
    return payme.handle(await request.body(), request.headers.get("authorization"))
```

Outside Django, implement `uzpay.Store` (7 short methods) on top of your database, or use
`MemoryStore` for tests.

## Options

| Option | Default | Meaning |
|---|---|---|
| `Payme(account_field=...)` | `"order_id"` | Name of the account field configured in your Payme cabinet |
| `Payme(test=True)` | `False` | Checkout links point to `test.paycom.uz` |
| `OrderHandler.can_cancel_paid` | `False` | Allow Payme to cancel (refund) a paid transaction |
| `Click(merchant_user_id=...)` | `None` | Added to checkout links if your Click service requires it |

## Error codes

uzpay answers with the codes each provider expects:

- **Click:** `-1` bad signature, `-2` wrong amount, `-4` already paid, `-5` order not found,
  `-6` transaction not found, `-7` `on_paid` raised, `-8` bad request, `-9` cancelled.
- **Payme:** `-32504` bad key, `-31001` wrong amount, `-31003` transaction not found,
  `-31007` cannot cancel, `-31008` cannot perform (state or timeout), `-31050` order not found,
  `-31051` order already paid, `-31052` order is being paid in another transaction.

## Check any Payme endpoint

`tools/payme_check.py` plays the role of Payme and runs 32 sandbox-style scenarios (bad key,
wrong amount, unknown order, retries, refunds, cancellations, 12-hour timeout, `GetStatement`)
against a live URL. It works with any Merchant API implementation, not only uzpay, and needs only
the standard library:

```bash
python tools/payme_check.py https://shop.uz/pay/payme/ --key TEST_KEY --orders 11,12,13 --amount 1000
```

A runnable demo shop lives in [examples/django_demo](https://github.com/hamidillomannopov-stack/uzpay/tree/main/examples/django_demo).

## Development

```bash
pip install -e ".[test]"
pytest
```

---

## O'zbekcha

**uzpay** — Click va Payme to'lov tizimlarini Python loyihangizga ulash uchun kutubxona.

**Nima qiladi:**
- to'lov havolasini yaratadi (`checkout_url`);
- Click va Payme serverlaridan keladigan so'rovlarni to'liq qayta ishlaydi: imzo va kalitni tekshiradi,
  tranzaksiya holatini saqlaydi, takroriy so'rovlarga to'g'ri javob beradi, 12 soatlik muddatni kuzatadi;
- Django uchun tayyor model, migratsiya va view'lar bor.

**Sizdan kerak bo'lgani** — `OrderHandler`'dan meros olib, uchta metod yozish:

| Metod | Vazifasi |
|---|---|
| `get_amount(order_id)` | Buyurtma summasini so'mda qaytaring, topilmasa `None` |
| `is_payable(order_id)` | Buyurtma allaqachon to'langan yoki yopilgan bo'lsa `False` |
| `on_paid(order_id, tx)` | Pul tushdi: buyurtmani «to'langan» deb belgilang |

Keyin yuqoridagi 2–4-qadamlarni bajaring. Click kabinetida **Prepare URL** va **Complete URL** uchun
bitta manzilni (`/pay/click/`) bering, Payme kabinetida esa endpoint sifatida `/pay/payme/` ni.

Savol va takliflar uchun issue oching, PR'lar mamnuniyat bilan qabul qilinadi.

## License

MIT
