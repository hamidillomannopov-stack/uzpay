#!/usr/bin/env python
"""Run the Payme Merchant API sandbox scenarios against a live endpoint over HTTP.

It plays the role of Payme: sends the same kinds of requests the Payme sandbox
(test.paycom.uz) sends, including the error cases, and checks the answers.
Works with any Merchant API implementation, not only uzpay. Stdlib only.

Usage:
    python tools/payme_check.py URL --key TEST_KEY --orders 11,12,13 --amount 1000

The three orders must exist, be unpaid and cost --amount so'm each.
They get paid, refunded and cancelled during the run, so use test orders.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
import time
import urllib.error
import urllib.request
import uuid

TIMEOUT_MS = 12 * 60 * 60 * 1000


class Checker:
    def __init__(self, url, key, field, orders, amount_som):
        self.url, self.key, self.field = url, key, field
        self.orders = orders
        self.tiyin = int(round(float(amount_som) * 100))
        self.passed = self.failed = 0
        self.seq = 0

    # ---- transport ---------------------------------------------------------

    def raw(self, body: bytes, key=None, auth=True):
        headers = {"Content-Type": "application/json"}
        if auth:
            token = base64.b64encode(f"Paycom:{self.key if key is None else key}".encode()).decode()
            headers["Authorization"] = f"Basic {token}"
        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                status, text = r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode(errors="replace")
        try:
            return status, json.loads(text)
        except ValueError:
            return status, {"_raw": text[:300]}

    def rpc(self, method, key=None, auth=True, **params):
        self.seq += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.seq, "method": method, "params": params}).encode()
        return self.raw(body, key=key, auth=auth)

    # ---- assertions --------------------------------------------------------

    def check(self, name, ok, detail=""):
        if ok:
            self.passed += 1
            print(f"  PASS  {name}")
        else:
            self.failed += 1
            print(f"  FAIL  {name}\n        {detail}")

    def expect_error(self, name, resp, codes):
        status, data = resp
        code = (data.get("error") or {}).get("code")
        lo, hi = codes if isinstance(codes, tuple) else (codes, codes)
        msg = (data.get("error") or {}).get("message")
        self.check(name, status == 200 and code is not None and lo <= code <= hi
                   and isinstance(msg, (dict, str)), f"HTTP {status}, got {data}")

    def expect_result(self, name, resp, **fields):
        status, data = resp
        res = data.get("result")
        ok = status == 200 and isinstance(res, dict) and all(res.get(k) == v for k, v in fields.items())
        self.check(name, ok, f"HTTP {status}, expected {fields}, got {data}")
        return res or {}

    def acc(self, order):
        return {self.field: str(order)}

    # ---- scenarios ---------------------------------------------------------

    def run(self):
        o1, o2, o3 = self.orders
        now = lambda: int(time.time() * 1000)  # noqa: E731
        tid = lambda: uuid.uuid4().hex[:24]  # noqa: E731

        print("Protocol and authorization")
        self.expect_error("wrong key -> -32504", self.rpc("CheckPerformTransaction", key="wrong",
                          amount=self.tiyin, account=self.acc(o1)), -32504)
        self.expect_error("no Authorization header -> -32504", self.rpc("CheckPerformTransaction", auth=False,
                          amount=self.tiyin, account=self.acc(o1)), -32504)
        self.expect_error("broken JSON -> -32700", self.raw(b"{oops"), -32700)
        self.expect_error("unknown method -> -32601", self.rpc("NoSuchMethod"), -32601)

        print("CheckPerformTransaction")
        self.expect_error("wrong amount -> -31001", self.rpc("CheckPerformTransaction",
                          amount=self.tiyin + 100, account=self.acc(o1)), -31001)
        self.expect_error("unknown order -> -31050..-31099", self.rpc("CheckPerformTransaction",
                          amount=self.tiyin, account=self.acc("999999999")), (-31099, -31050))
        self.expect_result("valid order -> allow", self.rpc("CheckPerformTransaction",
                           amount=self.tiyin, account=self.acc(o1)), allow=True)

        print("CreateTransaction")
        self.expect_error("unknown order -> -31050..-31099", self.rpc("CreateTransaction", id=tid(), time=now(),
                          amount=self.tiyin, account=self.acc("999999999")), (-31099, -31050))
        self.expect_error("wrong amount -> -31001", self.rpc("CreateTransaction", id=tid(), time=now(),
                          amount=self.tiyin + 100, account=self.acc(o1)), -31001)
        t1, t1_time = tid(), now()
        created = self.expect_result("create -> state 1", self.rpc("CreateTransaction", id=t1, time=t1_time,
                                     amount=self.tiyin, account=self.acc(o1)), state=1)
        again = self.expect_result("repeat create -> same transaction", self.rpc("CreateTransaction", id=t1,
                                   time=t1_time, amount=self.tiyin, account=self.acc(o1)), state=1)
        self.check("repeat create keeps create_time and id",
                   created.get("transaction") == again.get("transaction")
                   and created.get("create_time") == again.get("create_time"), f"{created} vs {again}")
        self.expect_error("second transaction for same order -> -31050..-31099",
                          self.rpc("CreateTransaction", id=tid(), time=now(), amount=self.tiyin,
                                   account=self.acc(o1)), (-31099, -31050))
        self.expect_error("create with time older than 12h -> -31008",
                          self.rpc("CreateTransaction", id=tid(), time=now() - TIMEOUT_MS - 60_000,
                                   amount=self.tiyin, account=self.acc(o3)), -31008)

        print("Check / Perform / Cancel")
        self.expect_error("CheckTransaction unknown id -> -31003", self.rpc("CheckTransaction", id=tid()), -31003)
        self.expect_error("PerformTransaction unknown id -> -31003", self.rpc("PerformTransaction", id=tid()), -31003)
        self.expect_error("CancelTransaction unknown id -> -31003",
                          self.rpc("CancelTransaction", id=tid(), reason=1), -31003)
        self.expect_result("check created -> state 1", self.rpc("CheckTransaction", id=t1), state=1, perform_time=0)
        done = self.expect_result("perform -> state 2", self.rpc("PerformTransaction", id=t1), state=2)
        self.expect_result("repeat perform -> same perform_time", self.rpc("PerformTransaction", id=t1),
                           state=2, perform_time=done.get("perform_time"))
        self.expect_error("CheckPerform on paid order -> -31050..-31099", self.rpc("CheckPerformTransaction",
                          amount=self.tiyin, account=self.acc(o1)), (-31099, -31050))
        self.expect_result("check performed -> state 2", self.rpc("CheckTransaction", id=t1), state=2)
        refund = self.rpc("CancelTransaction", id=t1, reason=5)
        if (refund[1].get("error") or {}).get("code") == -31007:
            self.check("cancel paid -> -31007 (refunds disabled by the shop)", True)
        else:
            self.expect_result("cancel paid -> state -2", refund, state=-2)
            self.expect_result("check refunded -> state -2, reason 5", self.rpc("CheckTransaction", id=t1),
                               state=-2, reason=5)

        t2 = tid()
        self.expect_result("create on second order", self.rpc("CreateTransaction", id=t2, time=now(),
                           amount=self.tiyin, account=self.acc(o2)), state=1)
        c = self.expect_result("cancel before perform -> state -1",
                               self.rpc("CancelTransaction", id=t2, reason=3), state=-1)
        self.expect_result("repeat cancel -> same cancel_time", self.rpc("CancelTransaction", id=t2, reason=3),
                           state=-1, cancel_time=c.get("cancel_time"))
        self.expect_error("perform cancelled -> -31008", self.rpc("PerformTransaction", id=t2), -31008)
        self.expect_result("check cancelled -> reason 3", self.rpc("CheckTransaction", id=t2), state=-1, reason=3)
        self.expect_error("create again with cancelled id -> -31008", self.rpc("CreateTransaction", id=t2,
                          time=now(), amount=self.tiyin, account=self.acc(o2)), -31008)

        print("GetStatement")
        _, data = self.rpc("GetStatement", **{"from": t1_time - 60_000, "to": now() + 60_000})
        rows = (data.get("result") or {}).get("transactions")
        ids = {r.get("id") for r in rows or []}
        self.check("statement lists our transactions", isinstance(rows, list) and {t1, t2} <= ids, f"got {data}")
        needed = {"id", "time", "amount", "account", "create_time", "perform_time", "cancel_time",
                  "transaction", "state", "reason"}
        self.check("statement rows have all fields", bool(rows) and all(needed <= set(r) for r in rows),
                   f"missing {needed - set(rows[0]) if rows else needed}")

        print(f"\n{self.passed} passed, {self.failed} failed")
        return self.failed == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--key", required=True, help="cashbox TEST KEY")
    ap.add_argument("--orders", required=True, help="three unpaid order ids, comma separated")
    ap.add_argument("--amount", required=True, help="price of each order in so'm")
    ap.add_argument("--account-field", default="order_id")
    a = ap.parse_args()
    orders = [o.strip() for o in a.orders.split(",") if o.strip()]
    if len(orders) != 3:
        ap.error("--orders needs exactly three ids")
    sys.exit(0 if Checker(a.url, a.key, a.account_field, orders, a.amount).run() else 1)


if __name__ == "__main__":
    main()
