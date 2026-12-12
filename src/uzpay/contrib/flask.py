"""Ready-made Flask views.

    # app.py
    from flask import Flask
    from uzpay.contrib.flask import click_view, payme_view
    from .payments import click, payme       # your configured Click / Payme objects

    app = Flask(__name__)
    app.add_url_rule("/pay/click/", view_func=click_view(click), methods=["POST"])
    app.add_url_rule("/pay/payme/", view_func=payme_view(payme), methods=["POST"])
"""

import json

from flask import Response, request


def click_view(click):
    """One endpoint for both Click Prepare and Complete URLs."""

    def click_webhook():
        if request.method != "POST":
            return Response(status=405, headers={"Allow": "POST"})
        result = click.handle(request.form)
        return Response(json.dumps(result), mimetype="application/json")

    return click_webhook


def payme_view(payme):
    def payme_webhook():
        if request.method != "POST":
            return Response(status=405, headers={"Allow": "POST"})
        result = payme.handle(request.get_data(), request.headers.get("Authorization"))
        return Response(
            json.dumps(result, ensure_ascii=False),
            mimetype="application/json",
        )

    return payme_webhook
