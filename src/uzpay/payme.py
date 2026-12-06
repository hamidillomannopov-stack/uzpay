"""Payme (Paycom) Merchant API, merchant side.

Docs: https://developer.help.paycom.uz/metody-merchant-api/
"""

from __future__ import annotations

import base64
import binascii
import hmac
import json
from decimal import Decimal
from typing import Any, Callable, Mapping, Optional, Union

from .core import OrderHandler, State, Store, Transaction, now_ms, to_decimal

CHECKOUT_URL = "https://checkout.paycom.uz"
TEST_CHECKOUT_URL = "https://test.paycom.uz"
PROVIDER = "payme"
TIMEOUT_MS = 12 * 60 * 60 * 1000  # a created transaction lives 12 hours


class Reason:
    """Cancel reasons (``reason`` in CancelTransaction / CheckTransaction)."""

    RECEIVER_NOT_FOUND = 1
    DEBIT_ERROR = 2
    TRANSACTION_ERROR = 3
    TIMEOUT = 4
    REFUND = 5
    UNKNOWN = 10


class PaymeError(Exception):
    PARSE_ERROR = -32700
    INVALID_REQUEST = -32600
    METHOD_NOT_FOUND = -32601
    INSUFFICIENT_PRIVILEGE = -32504
    INTERNAL = -32400
    WRONG_AMOUNT = -31001
    TRANSACTION_NOT_FOUND = -31003
    CANT_CANCEL = -31007
    CANT_PERFORM = -31008
    ORDER_NOT_FOUND = -31050
    ORDER_NOT_PAYABLE = -31051
    ORDER_BUSY = -31052

    MESSAGES = {
        -32700: ("Ошибка разбора JSON", "JSON xato", "Parse error"),
        -32600: ("Неверный запрос", "Noto'g'ri so'rov", "Invalid request"),
        -32601: ("Метод не найден", "Metod topilmadi", "Method not found"),
        -32504: ("Недостаточно привилегий", "Ruxsat yo'q", "Insufficient privilege"),
        -32400: ("Системная ошибка", "Tizim xatosi", "Internal error"),
        -31001: ("Неверная сумма", "Noto'g'ri summa", "Wrong amount"),
        -31003: ("Транзакция не найдена", "Tranzaksiya topilmadi", "Transaction not found"),
        -31007: ("Невозможно отменить транзакцию", "Tranzaksiyani bekor qilib bo'lmaydi", "Unable to cancel transaction"),
        -31008: ("Невозможно выполнить операцию", "Amalni bajarib bo'lmaydi", "Unable to perform operation"),
        -31050: ("Заказ не найден", "Buyurtma topilmadi", "Order not found"),
        -31051: ("Заказ уже оплачен или закрыт", "Buyurtma to'langan yoki yopilgan", "Order is already paid or closed"),
        -31052: ("Заказ ожидает оплаты в другой транзакции", "Buyurtma boshqa tranzaksiyada to'lanmoqda",
                 "Order is being paid in another transaction"),
    }

    def __init__(self, code: int, data: Any = None) -> None:
        super().__init__(code)
        self.code = code
        self.data = data

    def to_dict(self) -> dict:
        ru, uz, en = self.MESSAGES.get(self.code, self.MESSAGES[-32400])
        out = {"code": self.code, "message": {"ru": ru, "uz": uz, "en": en}}
        if self.data is not None:
            out["data"] = self.data
        return out


class Payme:
    """Merchant side of the Payme Merchant API.

    >>> payme = Payme(merchant_id="5e73...", key="SECRET", orders=MyOrders(), store=MemoryStore())
    >>> payme.checkout_url(order_id=42, amount=150000)       # amount in so'm
    >>> response = payme.handle(request.body, request.headers.get("Authorization"))
    """

    def __init__(self, merchant_id: str, key: str, orders: OrderHandler, store: Store,
                 account_field: str = "order_id", test: bool = False,
                 clock: Callable[[], int] = now_ms) -> None:
        self.merchant_id = merchant_id
        self.key = key
        self.account_field = account_field
        self.test = test
        self.orders = orders
        self.store = store
        self.clock = clock

    # ---- links -------------------------------------------------------------

    def checkout_url(self, order_id, amount, return_url: Optional[str] = None, lang: Optional[str] = None,
                     callback_timeout: Optional[int] = None) -> str:
        """Link that opens Payme's checkout for ``amount`` so'm."""
        parts = [f"m={self.merchant_id}", f"ac.{self.account_field}={order_id}", f"a={som_to_tiyin(amount)}"]
        if lang:
            parts.append(f"l={lang}")
        if return_url:
            parts.append(f"c={return_url}")
        if callback_timeout is not None:
            parts.append(f"ct={int(callback_timeout)}")
        encoded = base64.b64encode(";".join(parts).encode()).decode()
        return f"{TEST_CHECKOUT_URL if self.test else CHECKOUT_URL}/{encoded}"

    # ---- request handling --------------------------------------------------

    def check_auth(self, authorization: Optional[str]) -> bool:
        if not self.key or not authorization or not authorization.startswith("Basic "):
            return False  # an unset key must never let requests through
        try:
            login, _, password = base64.b64decode(authorization[6:].strip()).decode().partition(":")
        except (binascii.Error, UnicodeDecodeError):
            return False
        return login == "Paycom" and hmac.compare_digest(password.encode(), self.key.encode())

    def handle(self, body: Union[bytes, str, Mapping], authorization: Optional[str]) -> dict:
        """Handle one JSON-RPC request. Always answer HTTP 200 with the returned dict as JSON."""
        req_id = None
        try:
            if isinstance(body, Mapping):
                req = dict(body)
            else:
                try:
                    req = json.loads(body)
                except (ValueError, TypeError):
                    raise PaymeError(PaymeError.PARSE_ERROR)
            if not isinstance(req, dict):
                raise PaymeError(PaymeError.INVALID_REQUEST)
            req_id = req.get("id")
            if not self.check_auth(authorization):
                raise PaymeError(PaymeError.INSUFFICIENT_PRIVILEGE)
            method, params = req.get("method"), req.get("params")
            if not isinstance(method, str) or not isinstance(params, dict):
                raise PaymeError(PaymeError.INVALID_REQUEST)
            fn = self._methods().get(method)
            if fn is None:
                raise PaymeError(PaymeError.METHOD_NOT_FOUND, method)
            return {"jsonrpc": "2.0", "id": req_id, "result": fn(params)}
        except PaymeError as e:
            return {"jsonrpc": "2.0", "id": req_id, "error": e.to_dict()}

    def _methods(self) -> dict:
        return {
            "CheckPerformTransaction": self.check_perform_transaction,
            "CreateTransaction": self.create_transaction,
            "PerformTransaction": self.perform_transaction,
            "CancelTransaction": self.cancel_transaction,
            "CheckTransaction": self.check_transaction,
            "GetStatement": self.get_statement,
        }

    # ---- methods -----------------------------------------------------------

    def check_perform_transaction(self, params: dict) -> dict:
        order_id, amount = self._order_and_amount(params)
        self._check_order(order_id, amount)
        return {"allow": True}

    def create_transaction(self, params: dict) -> dict:
        payme_id = _required_str(params, "id")
        payme_time = _required_int(params, "time")
        order_id, amount = self._order_and_amount(params)

        tx = self.store.get(PROVIDER, payme_id)
        if tx:
            if not tx.is_active:
                raise PaymeError(PaymeError.CANT_PERFORM, "transaction")
            if self._expired(tx):
                self._cancel(tx, Reason.TIMEOUT)
                raise PaymeError(PaymeError.CANT_PERFORM, "timeout")
            return self._created(tx)

        self._check_order(order_id, amount)
        if self.clock() - payme_time >= TIMEOUT_MS:
            raise PaymeError(PaymeError.CANT_PERFORM, "timeout")
        if self.store.active_for_order(PROVIDER, order_id):
            raise PaymeError(PaymeError.ORDER_BUSY, self.account_field)

        tx = self.store.create(Transaction(
            provider=PROVIDER, external_id=payme_id, order_id=order_id, amount=amount,
            state=State.CREATED, create_time=self.clock(),
            extra={"time": payme_time, "account": params.get("account")},
        ))
        return self._created(tx)

    def perform_transaction(self, params: dict) -> dict:
        tx = self._get(params)
        if tx.is_performed:
            return {"transaction": str(tx.id), "perform_time": tx.perform_time, "state": tx.state}
        if not tx.is_active:
            raise PaymeError(PaymeError.CANT_PERFORM, "transaction")
        if self._expired(tx):
            self._cancel(tx, Reason.TIMEOUT)
            raise PaymeError(PaymeError.CANT_PERFORM, "timeout")

        tx.state, tx.perform_time = State.PERFORMED, self.clock()
        try:
            self.orders.on_paid(tx.order_id, tx)
        except Exception:
            raise PaymeError(PaymeError.INTERNAL)
        self.store.update(tx)
        return {"transaction": str(tx.id), "perform_time": tx.perform_time, "state": tx.state}

    def cancel_transaction(self, params: dict) -> dict:
        tx = self._get(params)
        reason = params.get("reason")
        if tx.is_active:
            self._cancel(tx, reason)
        elif tx.is_performed:
            if not self.orders.can_cancel_paid(tx.order_id, tx):
                raise PaymeError(PaymeError.CANT_CANCEL)
            self._cancel(tx, reason)
        return {"transaction": str(tx.id), "cancel_time": tx.cancel_time, "state": tx.state}

    def check_transaction(self, params: dict) -> dict:
        tx = self._get(params)
        return {
            "create_time": tx.create_time,
            "perform_time": tx.perform_time,
            "cancel_time": tx.cancel_time,
            "transaction": str(tx.id),
            "state": tx.state,
            "reason": tx.reason,
        }

    def get_statement(self, params: dict) -> dict:
        start, end = _required_int(params, "from"), _required_int(params, "to")
        return {"transactions": [{
            "id": tx.external_id,
            "time": tx.extra.get("time", tx.create_time),
            "amount": som_to_tiyin(tx.amount),
            "account": tx.extra.get("account") or {self.account_field: tx.order_id},
            "create_time": tx.create_time,
            "perform_time": tx.perform_time,
            "cancel_time": tx.cancel_time,
            "transaction": str(tx.id),
            "state": tx.state,
            "reason": tx.reason,
        } for tx in self.store.between(PROVIDER, start, end)]}

    # ---- helpers -----------------------------------------------------------

    def _order_and_amount(self, params: dict) -> tuple[str, Decimal]:
        tiyin = params.get("amount")
        if isinstance(tiyin, bool) or not isinstance(tiyin, (int, float)) or tiyin <= 0:
            raise PaymeError(PaymeError.WRONG_AMOUNT)
        account = params.get("account")
        if not isinstance(account, dict) or account.get(self.account_field) in (None, ""):
            raise PaymeError(PaymeError.ORDER_NOT_FOUND, self.account_field)
        return str(account[self.account_field]), Decimal(int(tiyin)) / 100

    def _check_order(self, order_id: str, amount: Decimal) -> None:
        due = self.orders.get_amount(order_id)
        if due is None:
            raise PaymeError(PaymeError.ORDER_NOT_FOUND, self.account_field)
        if not self.orders.is_payable(order_id):
            raise PaymeError(PaymeError.ORDER_NOT_PAYABLE, self.account_field)
        if som_to_tiyin(due) != som_to_tiyin(amount):
            raise PaymeError(PaymeError.WRONG_AMOUNT)

    def _get(self, params: dict) -> Transaction:
        tx = self.store.get(PROVIDER, _required_str(params, "id"))
        if tx is None:
            raise PaymeError(PaymeError.TRANSACTION_NOT_FOUND)
        return tx

    def _expired(self, tx: Transaction) -> bool:
        return self.clock() - tx.create_time > TIMEOUT_MS

    def _cancel(self, tx: Transaction, reason) -> None:
        tx.state = State.CANCELLED_AFTER_PERFORM if tx.is_performed else State.CANCELLED
        tx.cancel_time = self.clock()
        tx.reason = int(reason) if isinstance(reason, int) else Reason.UNKNOWN
        self.store.update(tx)
        self.orders.on_cancelled(tx.order_id, tx)

    @staticmethod
    def _created(tx: Transaction) -> dict:
        return {"create_time": tx.create_time, "transaction": str(tx.id), "state": tx.state}


def som_to_tiyin(amount) -> int:
    return int((to_decimal(amount) * 100).to_integral_value())


def _required_str(params: dict, name: str) -> str:
    v = params.get(name)
    if not isinstance(v, str) or not v:
        raise PaymeError(PaymeError.INVALID_REQUEST, name)
    return v


def _required_int(params: dict, name: str) -> int:
    v = params.get(name)
    if isinstance(v, bool) or not isinstance(v, int):
        raise PaymeError(PaymeError.INVALID_REQUEST, name)
    return v
