"""Ready-made Django views.

    # urls.py
    from uzpay.contrib.django.views import click_view, payme_view
    from .payments import click, payme       # your configured Click / Payme objects

    urlpatterns = [
        path("pay/click/", click_view(click)),
        path("pay/payme/", payme_view(payme)),
    ]
"""

from django.db import transaction
from django.http import HttpResponseNotAllowed, JsonResponse
from django.views.decorators.csrf import csrf_exempt


def click_view(click):
    """One endpoint for both Click Prepare and Complete URLs."""

    @csrf_exempt
    def view(request):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        with transaction.atomic():
            result = click.handle(request.POST)
        return JsonResponse(result)

    return view


def payme_view(payme):
    @csrf_exempt
    def view(request):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        with transaction.atomic():
            result = payme.handle(request.body, request.META.get("HTTP_AUTHORIZATION"))
        return JsonResponse(result, json_dumps_params={"ensure_ascii": False})

    return view
