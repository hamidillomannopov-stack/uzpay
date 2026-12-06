"""Click SHOP API (Prepare / Complete) merchant side.

Docs: https://docs.click.uz/click-api-request/
"""

from __future__ import annotations

import hashlib
import hmac
from decimal import Decimal, InvalidOperation
from typing import Callable, Mapping, Optional
from urllib.parse import urlencode

from .core import OrderHandler, State, Store, Transaction, now_ms, to_decimal

PAY_URL = "https://my.click.uz/services/pay"
PROVIDER = "click"

PREPARE = 0
COMPLETE = 1


class ClickError:
    SUCCESS = 0
    SIGN_CHECK_FAILED = -1
    INCORRECT_AMOUNT = -2
    ACTION_NOT_FOUND = -3
    ALREADY_PAID = -4
    ORDER_NOT_FOUND = -5
    TRANSACTION_NOT_FOUND = -6
    FAILED_TO_UPDATE = -7
    BAD_REQUEST = -8
    TRANSACTION_CANCELLED = -9

    NOTES = {
        0: "Success",
        -1: "SIGN CHECK FAILED!",
        -2: "Incorrect parameter amount",
        -3: "Action not found",
        -4: "Already paid",
        -5: "User does not exist",
        -6: "Transaction does not exist",
        -7: "Failed to update user",
        -8: "Error in request from click",
        -9: "Transaction cancelled",
    }


_REQUIRED = ("click_trans_id", "service_id", "merchant_trans_id", "amount", "action", "sign_time", "sign_string")


class Click:
    """Merchant side of the Click SHOP API.

    >>> click = Click(service_id=123, merchant_id=456, secret_key="...", orders=MyOrders(), store=MemoryStore())
    >>> click.checkout_url(order_id=42, amount=150000, return_url="https://shop.uz/thanks")
    >>> response = click.handle(request.POST)   # same view for Prepare and Complete
    """

    def __init__(self, service_id, merchant_id, secret_key: str, orders: OrderHandler, store: Store,
                 merchant_user_id=None, clock: Callable[[], int] = now_ms) -> None:
        self.service_id = str(service_id)
        self.merchant_id = str(merchant_id)
        self.secret_key = secret_key
        self.merchant_user_id = merchant_user_id
        self.orders = orders
        self.store = store
        self.clock = clock

    # ---- links -------------------------------------------------------------

    def checkout_url(self, order_id, amount, return_url: Optional[str] = None,
                     card_type: Optional[str] = None) -> str:
        """Link that opens Click's payment page for ``amount`` so'm."""
        params = {
            "service_id": self.service_id,
            "merchant_id": self.merchant_id,
            "amount": _fmt_amount(to_decimal(amount)),
            "transaction_param": str(order_id),
        }
        if self.merchant_user_id is not None:
            params["merchant_user_id"] = str(self.merchant_user_id)
        if return_url:
            params["return_url"] = return_url
        if card_type:
            params["card_type"] = card_type
        return f"{PAY_URL}?{urlencode(params)}"

    # ---- signature ---------------------------------------------------------

    def sign(self, p: Mapping[str, str]) -> str:
        parts = [p["click_trans_id"], p["service_id"], self.secret_key, p["merchant_trans_id"]]
        if str(p["action"]) == str(COMPLETE):
            parts.append(p.get("merchant_prepare_id", ""))
        parts += [p["amount"], p["action"], p["sign_time"]]
        return hashlib.md5("".join(str(x) for x in parts).encode()).hexdigest()

    # ---- request handling --------------------------------------------------

    def handle(self, params: Mapping[str, str]) -> dict:
        """Handle a Prepare or Complete request. Return the dict to send back as JSON."""
        p = {k: _first(params.get(k)) for k in (*_REQUIRED, "merchant_prepare_id", "error", "click_paydoc_id")}
        if any(p[k] in (None, "") for k in _REQUIRED):
            return self._reply(p, ClickError.BAD_REQUEST)
        if str(p["action"]) == str(COMPLETE) and not p["merchant_prepare_id"]:
            return self._reply(p, ClickError.BAD_REQUEST)
        if not hmac.compare_digest(self.sign(p).lower(), str(p["sign_string"]).lower()):
            return self._reply(p, ClickError.SIGN_CHECK_FAILED)
        if str(p["service_id"]) != self.service_id:
            return self._reply(p, ClickError.BAD_REQUEST)
        try:
            amount = Decimal(str(p["amount"]))
        except InvalidOperation:
            return self._reply(p, ClickError.INCORRECT_AMOUNT)

        action = str(p["action"])
        if action == str(PREPARE):
            return self._prepare(p, amount)
        if action == str(COMPLETE):
            return self._complete(p, amount)
        return self._reply(p, ClickError.ACTION_NOT_FOUND)

    def _prepare(self, p, amount: Decimal) -> dict:
        order_id = str(p["merchant_trans_id"])
        existing = self.store.get(PROVIDER, str(p["click_trans_id"]))
        if existing:
            if existing.is_performed:
                return self._reply(p, ClickError.ALREADY_PAID)
            if existing.is_cancelled:
                return self._reply(p, ClickError.TRANSACTION_CANCELLED)
            return self._reply(p, ClickError.SUCCESS, merchant_prepare_id=existing.id)

        due = self.orders.get_amount(order_id)
        if due is None:
            return self._reply(p, ClickError.ORDER_NOT_FOUND)
        if not self.orders.is_payable(order_id):
            return self._reply(p, ClickError.ALREADY_PAID)
        if to_decimal(due) != amount:
            return self._reply(p, ClickError.INCORRECT_AMOUNT)

        tx = self.store.create(Transaction(
            provider=PROVIDER, external_id=str(p["click_trans_id"]), order_id=order_id, amount=amount,
            state=State.CREATED, create_time=self.clock(),
            extra={"click_paydoc_id": p.get("click_paydoc_id")},
        ))
        return self._reply(p, ClickError.SUCCESS, merchant_prepare_id=tx.id)

    def _complete(self, p, amount: Decimal) -> dict:
        try:
            tx = self.store.get_by_id(PROVIDER, int(p["merchant_prepare_id"]))
        except (TypeError, ValueError):
            tx = None
        if tx is None or tx.external_id != str(p["click_trans_id"]) or tx.order_id != str(p["merchant_trans_id"]):
            return self._reply(p, ClickError.TRANSACTION_NOT_FOUND)
        if tx.is_performed:
            return self._reply(p, ClickError.ALREADY_PAID, merchant_confirm_id=tx.id)
        if tx.is_cancelled:
            return self._reply(p, ClickError.TRANSACTION_CANCELLED)

        if _int(p.get("error")) < 0:
            # Click reports a failure on its side: cancel our transaction.
            tx.state, tx.cancel_time = State.CANCELLED, self.clock()
            self.store.update(tx)
            self.orders.on_cancelled(tx.order_id, tx)
            return self._reply(p, ClickError.TRANSACTION_CANCELLED)

        if tx.amount != amount:
            return self._reply(p, ClickError.INCORRECT_AMOUNT)

        tx.state, tx.perform_time = State.PERFORMED, self.clock()
        try:
            self.orders.on_paid(tx.order_id, tx)
        except Exception:
            return self._reply(p, ClickError.FAILED_TO_UPDATE)
        self.store.update(tx)
        return self._reply(p, ClickError.SUCCESS, merchant_confirm_id=tx.id)

    @staticmethod
    def _reply(p, code: int, **extra) -> dict:
        out = {
            "click_trans_id": _int(p.get("click_trans_id")) if p.get("click_trans_id") else None,
            "merchant_trans_id": p.get("merchant_trans_id"),
            "error": code,
            "error_note": ClickError.NOTES[code],
        }
        out.update(extra)
        return out


def _first(v):
    # Django QueryDict.get / plain dicts give a str; parse_qs gives a list.
    if isinstance(v, (list, tuple)):
        return v[0] if v else None
    return v


def _int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _fmt_amount(d: Decimal) -> str:
    return str(d.quantize(Decimal("1"))) if d == d.to_integral_value() else f"{d:.2f}"
