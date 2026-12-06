import json

import pytest

pytest.importorskip("django")

from django.test import Client  # noqa: E402

from uzpay.contrib.django.models import PaymentTransaction  # noqa: E402

from . import django_urls  # noqa: E402
from .helpers import click_params, payme_auth  # noqa: E402

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def fresh_orders():
    django_urls.orders.__init__(A1="15000")


def test_click_flow():
    c = Client()
    r = c.post("/click/", click_params(django_urls.CLICK_SECRET, 0)).json()
    assert r["error"] == 0
    r = c.post("/click/", click_params(django_urls.CLICK_SECRET, 1, prepare_id=r["merchant_prepare_id"])).json()
    assert r["error"] == 0
    row = PaymentTransaction.objects.get()
    assert (row.provider, row.state, row.order_id) == ("click", 2, "A1")
    assert django_urls.orders.paid == ["A1"]


def test_payme_flow():
    c = Client()

    def rpc(method, **params):
        return c.post("/payme/", json.dumps({"id": 1, "method": method, "params": params}),
                      content_type="application/json", HTTP_AUTHORIZATION=payme_auth(django_urls.PAYME_KEY)).json()

    import time
    now = int(time.time() * 1000)
    assert rpc("CreateTransaction", id="p1", time=now, amount=1_500_000, account={"order_id": "A1"})["result"]["state"] == 1
    assert rpc("PerformTransaction", id="p1")["result"]["state"] == 2
    assert rpc("CheckTransaction", id="p1")["result"]["state"] == 2
    rows = rpc("GetStatement", **{"from": now - 1000, "to": now + 60_000})["result"]["transactions"]
    assert rows[0]["account"] == {"order_id": "A1"} and rows[0]["amount"] == 1_500_000
    assert PaymentTransaction.objects.get().state == 2


def test_get_not_allowed():
    assert Client().get("/payme/").status_code == 405
    assert Client().get("/click/").status_code == 405
