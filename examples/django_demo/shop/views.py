from decimal import Decimal, InvalidOperation

from django.shortcuts import get_object_or_404, redirect, render

from .models import Order
from .payments import click, payme


def index(request):
    if request.method == "POST":
        try:
            amount = Decimal(request.POST.get("amount", "1000"))
        except InvalidOperation:
            amount = Decimal("1000")
        order = Order.objects.create(title=request.POST.get("title") or "Test order", amount=max(amount, Decimal(1)))
        return redirect("order", pk=order.pk)
    return render(request, "shop/index.html", {"orders": Order.objects.order_by("-pk")[:20]})


def order(request, pk):
    o = get_object_or_404(Order, pk=pk)
    back = request.build_absolute_uri()
    return render(request, "shop/order.html", {
        "o": o,
        "payme_url": payme.checkout_url(o.pk, o.amount, return_url=back, lang="uz"),
        "click_url": click.checkout_url(o.pk, o.amount, return_url=back),
    })
