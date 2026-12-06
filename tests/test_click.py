from urllib.parse import parse_qs, urlparse

import pytest

from uzpay import Click, ClickError, MemoryStore

from .helpers import Clock, Orders, click_params

SECRET = "s3cret"


@pytest.fixture
def orders():
    return Orders(A1="15000", B2="99.50")


@pytest.fixture
def click(orders):
    return Click(service_id=10, merchant_id=20, secret_key=SECRET, orders=orders, store=MemoryStore(), clock=Clock())


def prepare(click, **kw):
    return click.handle(click_params(SECRET, 0, **kw))


def complete(click, prepare_id, **kw):
    return click.handle(click_params(SECRET, 1, prepare_id=prepare_id, **kw))


def test_checkout_url(click):
    url = click.checkout_url("A1", 15000, return_url="https://shop.uz/ok")
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://my.click.uz/services/pay?")
    assert q == {"service_id": ["10"], "merchant_id": ["20"], "amount": ["15000"],
                 "transaction_param": ["A1"], "return_url": ["https://shop.uz/ok"]}
    assert "amount=99.50" in click.checkout_url("B2", "99.5")


def test_happy_path(click, orders):
    r = prepare(click)
    assert r["error"] == 0 and r["merchant_prepare_id"] == 1 and r["click_trans_id"] == 111
    r = complete(click, 1)
    assert r["error"] == 0 and r["merchant_confirm_id"] == 1
    assert orders.paid == ["A1"]


def test_prepare_is_idempotent(click):
    assert prepare(click)["merchant_prepare_id"] == prepare(click)["merchant_prepare_id"]


def test_bad_sign(click):
    p = click_params(SECRET, 0)
    p["sign_string"] = "0" * 32
    assert click.handle(p)["error"] == ClickError.SIGN_CHECK_FAILED


def test_missing_params(click):
    p = click_params(SECRET, 0)
    del p["sign_time"]
    assert click.handle(p)["error"] == ClickError.BAD_REQUEST
    assert click.handle(click_params(SECRET, 1))["error"] == ClickError.BAD_REQUEST  # no prepare id


def test_other_service_id(click):
    assert prepare(click, service_id="77")["error"] == ClickError.BAD_REQUEST


def test_unknown_action(click):
    assert click.handle(click_params(SECRET, 5))["error"] == ClickError.ACTION_NOT_FOUND


def test_order_not_found(click):
    assert prepare(click, order="ZZ")["error"] == ClickError.ORDER_NOT_FOUND


def test_wrong_amount(click):
    assert prepare(click, amount="14999.00")["error"] == ClickError.INCORRECT_AMOUNT
    prepare(click)
    assert complete(click, 1, amount="1.00")["error"] == ClickError.INCORRECT_AMOUNT


def test_decimal_amount(click):
    assert prepare(click, order="B2", amount="99.50")["error"] == 0


def test_already_paid(click):
    prepare(click)
    complete(click, 1)
    assert complete(click, 1)["error"] == ClickError.ALREADY_PAID
    assert prepare(click)["error"] == ClickError.ALREADY_PAID
    assert prepare(click, click_trans_id="222")["error"] == ClickError.ALREADY_PAID


def test_unknown_prepare_id(click):
    assert complete(click, 42)["error"] == ClickError.TRANSACTION_NOT_FOUND
    prepare(click)
    assert complete(click, 1, click_trans_id="999")["error"] == ClickError.TRANSACTION_NOT_FOUND


def test_click_side_error_cancels(click, orders):
    prepare(click)
    assert complete(click, 1, error="-5017")["error"] == ClickError.TRANSACTION_CANCELLED
    assert orders.cancelled == ["A1"] and orders.paid == []
    assert complete(click, 1)["error"] == ClickError.TRANSACTION_CANCELLED
    assert prepare(click)["error"] == ClickError.TRANSACTION_CANCELLED


def test_on_paid_failure_keeps_transaction_open(click, orders):
    prepare(click)
    orders.on_paid = lambda *a: (_ for _ in ()).throw(RuntimeError("db down"))
    assert complete(click, 1)["error"] == ClickError.FAILED_TO_UPDATE
    del orders.on_paid
    assert complete(click, 1)["error"] == 0
