import json
import time

import pytest

pytest.importorskip("flask")

from flask import Flask  # noqa: E402

from uzpay import Click, MemoryStore, Payme  # noqa: E402
from uzpay.contrib.flask import click_view, payme_view  # noqa: E402

from .helpers import Orders, click_params, payme_auth  # noqa: E402

CLICK_SECRET = "s3cret"
PAYME_KEY = "payme-key"


@pytest.fixture
def ctx():
    orders = Orders(A1="15000")
    store = MemoryStore()
    click = Click(service_id=10, merchant_id=20, secret_key=CLICK_SECRET,
                  orders=orders, store=store)
    payme = Payme(merchant_id="m123", key=PAYME_KEY, orders=orders, store=store)

    app = Flask(__name__)
    app.add_url_rule("/click/", view_func=click_view(click), methods=["GET", "POST"])
    app.add_url_rule("/payme/", view_func=payme_view(payme), methods=["GET", "POST"])

    client = app.test_client()
    return client, orders


def test_click_flow(ctx):
    client, orders = ctx
    r = client.post("/click/", data=click_params(CLICK_SECRET, 0)).get_json()
    assert r["error"] == 0
    r = client.post("/click/", data=click_params(CLICK_SECRET, 1,
                    prepare_id=r["merchant_prepare_id"])).get_json()
    assert r["error"] == 0
    assert orders.paid == ["A1"]


def test_payme_flow(ctx):
    client, orders = ctx

    def rpc(method, **params):
        resp = client.post(
            "/payme/",
            data=json.dumps({"id": 1, "method": method, "params": params}),
            content_type="application/json",
            headers={"Authorization": payme_auth(PAYME_KEY)},
        )
        return resp

    now = int(time.time() * 1000)
    assert rpc("CreateTransaction", id="p1", time=now, amount=1_500_000,
               account={"order_id": "A1"}).get_json()["result"]["state"] == 1
    assert rpc("PerformTransaction", id="p1").get_json()["result"]["state"] == 2
    assert orders.paid == ["A1"]


def test_payme_response_not_ascii_escaped(ctx):
    client, _ = ctx
    # A bad key triggers a localized Cyrillic error message, it must not be \u-escaped.
    resp = client.post(
        "/payme/",
        data=json.dumps({"id": 1, "method": "CheckTransaction", "params": {"id": "x"}}),
        content_type="application/json",
        headers={"Authorization": payme_auth("wrong-key")},
    )
    body = resp.get_data(as_text=True)
    assert "\\u" not in body
    assert resp.get_json()["error"]["code"] == -32504


def test_get_not_allowed(ctx):
    client, _ = ctx
    assert client.get("/click/").status_code == 405
    assert client.get("/payme/").status_code == 405
