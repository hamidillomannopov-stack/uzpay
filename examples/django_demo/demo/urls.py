from django.urls import path

from shop import views
from shop.payments import click, payme
from uzpay.contrib.django.views import click_view, payme_view

urlpatterns = [
    path("", views.index, name="index"),
    path("order/<int:pk>/", views.order, name="order"),
    path("pay/click/", click_view(click)),
    path("pay/payme/", payme_view(payme)),
]
