# Contributing / Hissa qo'shish

Thanks for helping! Rahmat!

## Setup

```bash
git clone https://github.com/hamidillomannopov-stack/uzpay
cd uzpay
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[test]"
pytest
```

## Rules

- The core (`src/uzpay/*.py`) stays **dependency-free**. Framework code goes in `src/uzpay/contrib/`.
- Every behaviour change comes with a test. Protocol changes should cite the provider's docs in the PR.
- Never put real keys, card numbers or customer data in issues, tests or examples.
- Issues and PRs in English, O'zbekcha or Русский are all welcome.

## Good first issues

- Flask / FastAPI helpers in `contrib/`
- A `click_check.py` tool like `tools/payme_check.py`
- Uzum Bank / Paynet providers
- Payme receipts (fiscal data) support

## Security

Found a way to fake a payment? Please do **not** open a public issue. Use GitHub's
"Report a vulnerability" button on the Security tab instead.
