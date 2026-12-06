# Changelog

## 0.1.0 — unreleased

First release.

- Click SHOP API: checkout links, Prepare / Complete with signature check, all error codes.
- Payme Merchant API: checkout links and all six methods (`CheckPerformTransaction`, `CreateTransaction`,
  `PerformTransaction`, `CancelTransaction`, `CheckTransaction`, `GetStatement`), 12-hour timeout,
  refunds, one active transaction per order, localized error messages.
- `OrderHandler` hooks, `Store` interface, `MemoryStore`.
- Django app: `PaymentTransaction` model, `DjangoStore` with row locking, `click_view` / `payme_view`.
- `tools/payme_check.py`: 32-scenario Payme protocol check for any endpoint.
- Demo shop in `examples/django_demo`.
