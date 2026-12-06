import base64
import hashlib
from decimal import Decimal

from uzpay import OrderHandler


class Orders(OrderHandler):
    """Tiny order book for tests: {order_id: amount}."""

    def __init__(self, **orders):
        self.amounts = {k: Decimal(v) for k, v in orders.items()}
        self.paid = []
        self.cancelled = []
        self.refundable = False

    def get_amount(self, order_id):
        return self.amounts.get(order_id)

    def is_payable(self, order_id):
        return order_id not in self.paid

    def on_paid(self, order_id, tx):
        self.paid.append(order_id)

    def on_cancelled(self, order_id, tx):
        self.cancelled.append(order_id)
        if order_id in self.paid:
            self.paid.remove(order_id)

    def can_cancel_paid(self, order_id, tx):
        return self.refundable


class Clock:
    def __init__(self, t=1_700_000_000_000):
        self.t = t

    def __call__(self):
        return self.t


def click_params(secret, action, click_trans_id="111", order="A1", amount="15000.00",
                 prepare_id=None, error="0", service_id="10"):
    p = {
        "click_trans_id": click_trans_id, "service_id": service_id, "click_paydoc_id": "999",
        "merchant_trans_id": order, "amount": amount, "action": str(action), "error": error,
        "error_note": "Success", "sign_time": "2026-12-06 10:00:00",
    }
    if prepare_id is not None:
        p["merchant_prepare_id"] = str(prepare_id)
    raw = p["click_trans_id"] + p["service_id"] + secret + p["merchant_trans_id"]
    if action == 1:
        raw += p.get("merchant_prepare_id", "")
    raw += p["amount"] + p["action"] + p["sign_time"]
    p["sign_string"] = hashlib.md5(raw.encode()).hexdigest()
    return p


def payme_auth(key):
    return "Basic " + base64.b64encode(f"Paycom:{key}".encode()).decode()
