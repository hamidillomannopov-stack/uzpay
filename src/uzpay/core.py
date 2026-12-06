"""Shared building blocks: transaction record, order hooks and storage."""

from __future__ import annotations

import itertools
import threading
import time
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any, Iterable, Optional


class State:
    """Transaction states (the same numbers Payme uses)."""

    CREATED = 1
    PERFORMED = 2
    CANCELLED = -1
    CANCELLED_AFTER_PERFORM = -2


def now_ms() -> int:
    return int(time.time() * 1000)


def to_decimal(value: Any) -> Decimal:
    """Convert an amount in so'm (int, str, float or Decimal) to Decimal."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        value = repr(value)
    return Decimal(str(value))


@dataclass
class Transaction:
    """One payment attempt coming from a provider.

    ``amount`` is always in so'm (Decimal), even for Payme, which talks in tiyin.
    """

    provider: str
    external_id: str
    order_id: str
    amount: Decimal
    state: int = State.CREATED
    create_time: int = 0
    perform_time: int = 0
    cancel_time: int = 0
    reason: Optional[int] = None
    extra: dict = field(default_factory=dict)
    id: Optional[int] = None

    @property
    def is_active(self) -> bool:
        return self.state == State.CREATED

    @property
    def is_performed(self) -> bool:
        return self.state == State.PERFORMED

    @property
    def is_cancelled(self) -> bool:
        return self.state in (State.CANCELLED, State.CANCELLED_AFTER_PERFORM)


class OrderHandler:
    """Connect uzpay to your own orders. Subclass it and override the methods.

    Only :meth:`get_amount` and :meth:`on_paid` are required.
    """

    def get_amount(self, order_id: str) -> Optional[Any]:
        """Return the amount due for ``order_id`` in so'm, or ``None`` if there is no such order."""
        raise NotImplementedError

    def is_payable(self, order_id: str) -> bool:
        """Return ``False`` if the order is already paid, cancelled or otherwise closed."""
        return True

    def on_paid(self, order_id: str, tx: Transaction) -> None:
        """Called once, when the money has been received. Mark the order paid here."""
        raise NotImplementedError

    def on_cancelled(self, order_id: str, tx: Transaction) -> None:
        """Called when a transaction is cancelled (before or after payment)."""

    def can_cancel_paid(self, order_id: str, tx: Transaction) -> bool:
        """Allow Payme to cancel (refund) an already paid transaction. Default: no."""
        return False


class Store:
    """Where transactions are kept. Use :class:`MemoryStore` for tests or the Django store."""

    def get(self, provider: str, external_id: str) -> Optional[Transaction]:
        raise NotImplementedError

    def get_by_id(self, provider: str, tx_id: int) -> Optional[Transaction]:
        raise NotImplementedError

    def create(self, tx: Transaction) -> Transaction:
        """Save a new transaction and return it with ``id`` filled in."""
        raise NotImplementedError

    def update(self, tx: Transaction) -> None:
        raise NotImplementedError

    def active_for_order(self, provider: str, order_id: str) -> Optional[Transaction]:
        """Return a transaction in state CREATED for this order, if any."""
        raise NotImplementedError

    def between(self, provider: str, from_ms: int, to_ms: int) -> Iterable[Transaction]:
        """Transactions created in ``[from_ms, to_ms]``, oldest first."""
        raise NotImplementedError


class MemoryStore(Store):
    """Thread-safe in-memory store. Fine for tests and demos, not for production."""

    def __init__(self) -> None:
        self._rows: dict[int, Transaction] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def get(self, provider, external_id):
        with self._lock:
            for tx in self._rows.values():
                if tx.provider == provider and tx.external_id == external_id:
                    return replace(tx)
        return None

    def get_by_id(self, provider, tx_id):
        with self._lock:
            tx = self._rows.get(int(tx_id))
            return replace(tx) if tx and tx.provider == provider else None

    def create(self, tx):
        with self._lock:
            tx = replace(tx, id=next(self._ids))
            self._rows[tx.id] = replace(tx)
            return tx

    def update(self, tx):
        with self._lock:
            self._rows[tx.id] = replace(tx)

    def active_for_order(self, provider, order_id):
        with self._lock:
            for tx in self._rows.values():
                if tx.provider == provider and tx.order_id == order_id and tx.is_active:
                    return replace(tx)
        return None

    def between(self, provider, from_ms, to_ms):
        with self._lock:
            rows = [replace(t) for t in self._rows.values()
                    if t.provider == provider and from_ms <= t.create_time <= to_ms]
        return sorted(rows, key=lambda t: t.create_time)
