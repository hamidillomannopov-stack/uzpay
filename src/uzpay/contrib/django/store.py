from django.db import transaction as db_transaction

from ...core import Store, Transaction
from .models import PaymentTransaction

_FIELDS = ("provider", "external_id", "order_id", "amount", "state", "create_time",
           "perform_time", "cancel_time", "reason", "extra")


def _to_tx(row: PaymentTransaction) -> Transaction:
    return Transaction(id=row.pk, **{f: getattr(row, f) for f in _FIELDS})


class DjangoStore(Store):
    """Keeps transactions in the ``PaymentTransaction`` model.

    Rows are locked with SELECT ... FOR UPDATE when called inside ``transaction.atomic``
    (the bundled views always are).
    """

    def _qs(self):
        qs = PaymentTransaction.objects.all()
        if db_transaction.get_connection().in_atomic_block:
            qs = qs.select_for_update()
        return qs

    def get(self, provider, external_id):
        row = self._qs().filter(provider=provider, external_id=external_id).first()
        return _to_tx(row) if row else None

    def get_by_id(self, provider, tx_id):
        row = self._qs().filter(provider=provider, pk=tx_id).first()
        return _to_tx(row) if row else None

    def create(self, tx):
        row = PaymentTransaction.objects.create(**{f: getattr(tx, f) for f in _FIELDS})
        return _to_tx(row)

    def update(self, tx):
        PaymentTransaction.objects.filter(pk=tx.id).update(**{f: getattr(tx, f) for f in _FIELDS})

    def active_for_order(self, provider, order_id):
        row = self._qs().filter(provider=provider, order_id=order_id, state=1).first()
        return _to_tx(row) if row else None

    def between(self, provider, from_ms, to_ms):
        rows = PaymentTransaction.objects.filter(
            provider=provider, create_time__gte=from_ms, create_time__lte=to_ms).order_by("create_time")
        return [_to_tx(r) for r in rows]
