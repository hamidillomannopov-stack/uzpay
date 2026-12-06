from django.conf import settings

from uzpay import Click, OrderHandler, Payme
from uzpay.contrib.django.store import DjangoStore

from .models import Order


class ShopOrders(OrderHandler):
    def get_amount(self, order_id):
        if not str(order_id).isdigit():
            return None
        order = Order.objects.filter(pk=order_id).first()
        return order.amount if order else None

    def is_payable(self, order_id):
        return Order.objects.filter(pk=order_id, status="new").exists()

    def on_paid(self, order_id, tx):
        Order.objects.filter(pk=order_id).update(status="paid")

    def on_cancelled(self, order_id, tx):
        # A payment attempt was cancelled: the order can be paid again.
        Order.objects.filter(pk=order_id, status="paid").update(status="new")

    def can_cancel_paid(self, order_id, tx):
        # The Payme sandbox checks refunds too; a real shop decides this per order.
        return True


orders = ShopOrders()
store = DjangoStore()

payme = Payme(merchant_id=settings.PAYME_MERCHANT_ID, key=settings.PAYME_KEY,
              orders=orders, store=store, test=settings.PAYME_TEST)
click = Click(service_id=settings.CLICK_SERVICE_ID, merchant_id=settings.CLICK_MERCHANT_ID,
              secret_key=settings.CLICK_SECRET_KEY, orders=orders, store=store)
