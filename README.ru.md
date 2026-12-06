# uzpay

[![tests](https://github.com/hamidillomannopov-stack/uzpay/actions/workflows/tests.yml/badge.svg)](https://github.com/hamidillomannopov-stack/uzpay/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/hamidillomannopov-stack/uzpay/blob/main/LICENSE)

**Click и Payme для Python — просто и надёжно.** Генерация платёжных ссылок и серверные вебхуки для двух основных платёжных систем Узбекистана с готовой интеграцией для Django.

[English README](README.md)

## Почему uzpay

- **Оба провайдера — один API.** Click и Payme используют один и тот же `OrderHandler` и общую таблицу транзакций, поэтому подключение второго провайдера занимает три строки вместо отдельной интеграции.
- **Проверка протокола, которую можно направить на продакшн.** `tools/payme_check.py` имитирует Payme и прогоняет 32 сценария против любого эндпоинта (написанного на uzpay или нет).
- **Никаких лишних зависимостей.** Ядро написано на чистой стандартной библиотеке Python.

## Возможности

- Без зависимостей в ядре: работает с Django, FastAPI, Flask или обычным WSGI.
- Полная поддержка протоколов: Click Prepare/Complete с проверкой подписи; все шесть методов Payme Merchant API, включая 12-часовой таймаут, идемпотентные повторы, отмены и `GetStatement`.
- Вы пишете три небольших метода («сколько стоит заказ», «заказ оплачен», опционально «заказ отменён»). Машину состояний транзакций ведёт uzpay.
- Протестировано: 31 модульный тест плюс 32 HTTP-сценария проверки протокола Payme.

## Установка

```bash
pip install uzpay            # ядро
pip install "uzpay[django]"  # с приложением Django
```

## 1. Опишите ваши заказы

```python
from uzpay import OrderHandler

class ShopOrders(OrderHandler):
    def get_amount(self, order_id):
        order = Order.objects.filter(pk=order_id).first()
        return order.total if order else None       # в сумах; None = заказ не найден

    def is_payable(self, order_id):
        return Order.objects.filter(pk=order_id, status="new").exists()

    def on_paid(self, order_id, tx):
        Order.objects.filter(pk=order_id).update(status="paid")

    def on_cancelled(self, order_id, tx):            # опционально
        ...
```

## 2. Настройте провайдеров

```python
from uzpay import Click, Payme
from uzpay.contrib.django.store import DjangoStore   # или MemoryStore / ваш собственный Store

click = Click(service_id=CLICK_SERVICE_ID, merchant_id=CLICK_MERCHANT_ID,
              secret_key=CLICK_SECRET_KEY, orders=ShopOrders(), store=DjangoStore())

payme = Payme(merchant_id=PAYME_MERCHANT_ID, key=PAYME_KEY,
              orders=ShopOrders(), store=DjangoStore(),
              test=False)                            # True -> test.paycom.uz
```

## 3. Отправьте покупателя на оплату

```python
click.checkout_url(order.pk, order.total, return_url="https://shop.uz/thanks")
payme.checkout_url(order.pk, order.total, return_url="https://shop.uz/thanks", lang="ru")
```

Суммы всегда передаются в **сумах**. Конвертацию в тийины для Payme библиотека выполняет сама.

## 4. Приём вебхуков

### Django

```python
# settings.py
INSTALLED_APPS += ["uzpay.contrib.django"]   # затем: python manage.py migrate

# urls.py
from uzpay.contrib.django.views import click_view, payme_view

urlpatterns += [
    path("pay/click/", click_view(click)),   # укажите как Prepare URL и Complete URL в Click
    path("pay/payme/", payme_view(payme)),   # укажите как endpoint в кабинете Payme
]
```

Обработчики выполняются внутри `transaction.atomic()` и блокируют строку транзакции, поэтому параллельные повторные запросы безопасны.
Транзакции сохраняются в модели `PaymentTransaction`.
