# uzpay

[![tests](https://github.com/hamidillomannopov-stack/uzpay/actions/workflows/tests.yml/badge.svg)](https://github.com/hamidillomannopov-stack/uzpay/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/hamidillomannopov-stack/uzpay/blob/main/LICENSE)

[English](https://github.com/hamidillomannopov-stack/uzpay/blob/main/README.md) · [O'zbekcha](https://github.com/hamidillomannopov-stack/uzpay/blob/main/README.md#ozbekcha) · Русский

**Click и Payme для Python - сделано правильно.** Платёжные ссылки и серверные протоколы вебхуков
двух основных платёжных систем Узбекистана, с готовой интеграцией для Django.

## Зачем нужен uzpay

- **Оба провайдера, один API.** Click и Payme используют общий `OrderHandler` и одну таблицу
  транзакций, поэтому подключение второго провайдера займёт три строки, а не повторную интеграцию.
- **Проверка протокола, которую можно направить на основной сервер.** `tools/payme_check.py` выполняет роль
  Payme и прогоняет 32 сценария на любом эндпоинте, написан он с uzpay или без.
- **Ничего устанавливать не нужно.** Ядро написано только на стандартной библиотеке.

## Возможности

- Без зависимостей в ядре: работает с Django, FastAPI, Flask или чистым WSGI.
- Полный протокол: Click Prepare/Complete с проверкой подписи; все шесть методов Payme Merchant API,
  включая 12-часовой таймаут, идемпотентные повторы, отмены и `GetStatement`.
- Вы пишете три небольших метода («сколько стоит этот заказ», «заказ оплачен», при желании «заказ отменён»).
  Машину состояний транзакций ведёт uzpay.
- Протестировано: 31 юнит-тест и HTTP-проверка протокола Payme из 32 сценариев.

## Установка

```bash
pip install uzpay            # core
pip install "uzpay[django]"  # with the Django app
```

## 1. Расскажите uzpay о ваших заказах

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

## 2. Настройте провайдеров

```python
from uzpay import Click, Payme
from uzpay.contrib.django.store import DjangoStore   # or MemoryStore / your own Store

click = Click(service_id=CLICK_SERVICE_ID, merchant_id=CLICK_MERCHANT_ID,
              secret_key=CLICK_SECRET_KEY, orders=ShopOrders(), store=DjangoStore())

payme = Payme(merchant_id=PAYME_MERCHANT_ID, key=PAYME_KEY,
              orders=ShopOrders(), store=DjangoStore(),
              test=False)                            # True -> test.paycom.uz
```

## 3. Отправьте покупателя на оплату

```python
click.checkout_url(order.pk, order.total, return_url="https://shop.uz/thanks")
payme.checkout_url(order.pk, order.total, return_url="https://shop.uz/thanks", lang="uz")
```

Суммы всегда указываются в **сумах** (so'm). Для Payme uzpay сам переводит их в тийины.

## 4. Принимайте вебхуки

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

Представления выполняются внутри `transaction.atomic()` и блокируют строку транзакции, поэтому
параллельные повторные запросы безопасны. Транзакции отображаются в модели `PaymentTransaction`.

### FastAPI (или что угодно другое)

```python
@app.post("/pay/click")
async def click_hook(request: Request):
    return click.handle(dict(await request.form()))

@app.post("/pay/payme")
async def payme_hook(request: Request):
    return payme.handle(await request.body(), request.headers.get("authorization"))
```

Вне Django реализуйте `uzpay.Store` (7 коротких методов) поверх вашей базы данных или используйте
`MemoryStore` для тестов.

## Параметры

| Параметр | По умолчанию | Значение |
|---|---|---|
| `Payme(account_field=...)` | `"order_id"` | Имя поля счёта (account), настроенного в кабинете Payme |
| `Payme(test=True)` | `False` | Платёжные ссылки ведут на `test.paycom.uz` |
| `OrderHandler.can_cancel_paid` | `False` | Разрешить Payme отменять (возвращать деньги за) оплаченную транзакцию |
| `Click(merchant_user_id=...)` | `None` | Добавляется в платёжные ссылки, если ваш сервис Click этого требует |

## Коды ошибок

uzpay отвечает кодами, которые ожидает каждый провайдер:

- **Click:** `-1` неверная подпись, `-2` неверная сумма, `-4` уже оплачено, `-5` заказ не найден,
  `-6` транзакция не найдена, `-7` `on_paid` вызвал исключение, `-8` неверный запрос, `-9` отменено.
- **Payme:** `-32504` неверный ключ, `-31001` неверная сумма, `-31003` транзакция не найдена,
  `-31007` невозможно отменить, `-31008` невозможно выполнить (состояние или таймаут), `-31050` заказ не найден,
  `-31051` заказ уже оплачен, `-31052` заказ оплачивается в другой транзакции.

## Проверка любого эндпоинта Payme

`tools/payme_check.py` выполняет роль Payme и прогоняет 32 сценария в стиле песочницы (неверный ключ,
неверная сумма, неизвестный заказ, повторы, возвраты, отмены, 12-часовой таймаут, `GetStatement`)
на работающем URL. Он подходит для любой реализации Merchant API, не только для uzpay, и требует
только стандартную библиотеку:

```bash
python tools/payme_check.py https://shop.uz/pay/payme/ --key TEST_KEY --orders 11,12,13 --amount 1000
```

Готовый демо-магазин лежит в [examples/django_demo](https://github.com/hamidillomannopov-stack/uzpay/tree/main/examples/django_demo).

## Разработка

```bash
pip install -e ".[test]"
pytest
```

---

## Лицензия

MIT