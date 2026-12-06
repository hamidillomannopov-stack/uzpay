from django.urls import path

from uzpay import Click, Payme
from uzpay.contrib.django.store import DjangoStore
from uzpay.contrib.django.views import click_view, payme_view

from .helpers import Orders

CLICK_SECRET = "s3cret"
PAYME_KEY = "payme-key"

orders = Orders(A1="15000")
click = Click(service_id=10, merchant_id=20, secret_key=CLICK_SECRET, orders=orders, store=DjangoStore())
payme = Payme(merchant_id="m123", key=PAYME_KEY, orders=orders, store=DjangoStore())

urlpatterns = [
    path("click/", click_view(click)),
    path("payme/", payme_view(payme)),
]
