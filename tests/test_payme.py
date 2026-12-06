import base64
import json

import pytest

from uzpay import MemoryStore, Payme, PaymeError, Reason, State
from uzpay.payme import TIMEOUT_MS

from .helpers import Clock, Orders, payme_auth

KEY = "payme-key"


@pytest.fixture
def orders():
    return Orders(A1="15000", B2="99.50")


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def payme(orders, clock):
    return Payme(merchant_id="m123", key=KEY, orders=orders, store=MemoryStore(), clock=clock)


def call(payme, method, auth=None, **params):
    body = json.dumps({"id": 7, "method": method, "params": params})
    return payme.handle(body, auth or payme_auth(KEY))


def create(payme, clock, tid="t1", order="A1", amount=1_500_000):
    return call(payme, "CreateTransaction", id=tid, time=clock(), amount=amount, account={"order_id": order})


def code(r):
    return r["error"]["code"]


def test_checkout_url(payme):
    url = payme.checkout_url("A1", 15000, return_url="https://shop.uz/ok", lang="uz")
    assert url.startswith("https://checkout.paycom.uz/")
    assert base64.b64decode(url.rsplit("/", 1)[1]).decode() == \
        "m=m123;ac.order_id=A1;a=1500000;l=uz;c=https://shop.uz/ok"
    payme.test = True
    assert payme.checkout_url("A1", 1).startswith("https://test.paycom.uz/")


def test_auth(payme):
    assert code(call(payme, "CheckTransaction", auth="Basic " + base64.b64encode(b"Paycom:bad").decode(),
                     id="x")) == PaymeError.INSUFFICIENT_PRIVILEGE
    assert code(call(payme, "CheckTransaction", auth="Bearer x", id="x")) == PaymeError.INSUFFICIENT_PRIVILEGE
    assert code(call(payme, "CheckTransaction", auth="Basic !!!", id="x")) == PaymeError.INSUFFICIENT_PRIVILEGE


def test_empty_key_rejects_everything(orders):
    p = Payme(merchant_id="m", key="", orders=orders, store=MemoryStore())
    assert code(call(p, "CheckTransaction", auth=payme_auth(""), id="x")) == PaymeError.INSUFFICIENT_PRIVILEGE


def test_protocol_errors(payme):
    assert code(payme.handle(b"{not json", payme_auth(KEY))) == PaymeError.PARSE_ERROR
    assert code(payme.handle(b"[]", payme_auth(KEY))) == PaymeError.INVALID_REQUEST
    r = call(payme, "ChangePassword", password="x")
    assert code(r) == PaymeError.METHOD_NOT_FOUND and r["id"] == 7
    assert set(r["error"]["message"]) == {"ru", "uz", "en"}


def test_check_perform(payme):
    assert call(payme, "CheckPerformTransaction", amount=1_500_000, account={"order_id": "A1"})["result"] == {"allow": True}
    assert call(payme, "CheckPerformTransaction", amount=9_950, account={"order_id": "B2"})["result"] == {"allow": True}
    assert code(call(payme, "CheckPerformTransaction", amount=1, account={"order_id": "A1"})) == PaymeError.WRONG_AMOUNT
    r = call(payme, "CheckPerformTransaction", amount=100, account={"order_id": "ZZ"})
    assert code(r) == PaymeError.ORDER_NOT_FOUND and r["error"]["data"] == "order_id"
    assert code(call(payme, "CheckPerformTransaction", amount=100, account={})) == PaymeError.ORDER_NOT_FOUND
    assert code(call(payme, "CheckPerformTransaction", amount=-5, account={"order_id": "A1"})) == PaymeError.WRONG_AMOUNT


def test_full_payment(payme, orders, clock):
    r = create(payme, clock)["result"]
    assert r == {"create_time": clock(), "transaction": "1", "state": State.CREATED}
    assert create(payme, clock)["result"] == r  # idempotent

    clock.t += 1000
    r = call(payme, "PerformTransaction", id="t1")["result"]
    assert r == {"transaction": "1", "perform_time": clock(), "state": State.PERFORMED}
    assert orders.paid == ["A1"]
    clock.t += 1000
    assert call(payme, "PerformTransaction", id="t1")["result"] == r  # idempotent, on_paid not called twice
    assert orders.paid == ["A1"]

    r = call(payme, "CheckTransaction", id="t1")["result"]
    assert r["state"] == 2 and r["perform_time"] > r["create_time"] and r["cancel_time"] == 0 and r["reason"] is None
    assert code(create(payme, clock)) == PaymeError.CANT_PERFORM


def test_order_busy_and_paid(payme, clock):
    create(payme, clock)
    assert code(create(payme, clock, tid="t2")) == PaymeError.ORDER_BUSY
    call(payme, "PerformTransaction", id="t1")
    assert code(create(payme, clock, tid="t3")) == PaymeError.ORDER_NOT_PAYABLE


def test_unknown_transaction(payme):
    for m in ("PerformTransaction", "CheckTransaction"):
        assert code(call(payme, m, id="nope")) == PaymeError.TRANSACTION_NOT_FOUND
    assert code(call(payme, "CancelTransaction", id="nope", reason=1)) == PaymeError.TRANSACTION_NOT_FOUND


def test_cancel_before_payment(payme, orders, clock):
    create(payme, clock)
    r = call(payme, "CancelTransaction", id="t1", reason=Reason.DEBIT_ERROR)["result"]
    assert r["state"] == State.CANCELLED and orders.cancelled == ["A1"]
    assert call(payme, "CancelTransaction", id="t1", reason=3)["result"] == r  # idempotent
    assert call(payme, "CheckTransaction", id="t1")["result"]["reason"] == Reason.DEBIT_ERROR
    assert code(call(payme, "PerformTransaction", id="t1")) == PaymeError.CANT_PERFORM
    assert "result" in create(payme, clock, tid="t2")  # order is free again


def test_cancel_after_payment(payme, orders, clock):
    create(payme, clock)
    call(payme, "PerformTransaction", id="t1")
    assert code(call(payme, "CancelTransaction", id="t1", reason=5)) == PaymeError.CANT_CANCEL
    orders.refundable = True
    r = call(payme, "CancelTransaction", id="t1", reason=Reason.REFUND)["result"]
    assert r["state"] == State.CANCELLED_AFTER_PERFORM and orders.paid == []


def test_timeout(payme, orders, clock):
    create(payme, clock)
    clock.t += TIMEOUT_MS + 1
    assert code(call(payme, "PerformTransaction", id="t1")) == PaymeError.CANT_PERFORM
    r = call(payme, "CheckTransaction", id="t1")["result"]
    assert r["state"] == State.CANCELLED and r["reason"] == Reason.TIMEOUT
    assert orders.paid == []


def test_create_with_stale_payme_time(payme, clock):
    r = call(payme, "CreateTransaction", id="t1", time=clock() - TIMEOUT_MS, amount=1_500_000,
             account={"order_id": "A1"})
    assert code(r) == PaymeError.CANT_PERFORM


def test_get_statement(payme, clock):
    create(payme, clock)
    clock.t += 10
    create(payme, clock, tid="t2", order="B2", amount=9_950)
    rows = call(payme, "GetStatement", **{"from": 0, "to": clock()})["result"]["transactions"]
    assert [r["id"] for r in rows] == ["t1", "t2"]
    assert rows[1]["amount"] == 9_950 and rows[1]["account"] == {"order_id": "B2"}
    assert call(payme, "GetStatement", **{"from": clock() + 1, "to": clock() + 2})["result"] == {"transactions": []}


def test_custom_account_field(orders, clock):
    p = Payme(merchant_id="m", key=KEY, orders=orders, store=MemoryStore(), account_field="invoice", clock=clock)
    assert "ac.invoice=A1" in base64.b64decode(p.checkout_url("A1", 1).rsplit("/", 1)[1]).decode()
    r = call(p, "CheckPerformTransaction", amount=1_500_000, account={"invoice": "A1"})
    assert r["result"] == {"allow": True}
