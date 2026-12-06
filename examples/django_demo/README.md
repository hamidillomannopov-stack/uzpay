# uzpay demo (Django)

Kichik do'kon: buyurtma yaratadi, Payme / Click havolalarini beradi va ularning so'rovlarini
`uzpay` orqali qabul qiladi. Sandbox'da sinash uchun mo'ljallangan.

## Lokal ishga tushirish

```bash
pip install -e "../..[django]"
python manage.py migrate
PAYME_KEY=local-test-key PAYME_MERCHANT_ID=local DJANGO_DEBUG=1 python manage.py runserver 8040
```

Payme rolini o'ynaydigan tekshiruv (32 ssenariy):

```bash
python manage.py create_orders 3 --amount 1000          # -> 4,5,6
python ../../tools/payme_check.py http://localhost:8040/pay/payme/ \
       --key local-test-key --orders 4,5,6 --amount 1000
```

## Payme sandbox'da sinash (kassa ochilgandan keyin)

1. **merchant.payme.uz** da kassa yarating. Kassa sozlamalaridan quyidagilarni oling:
   kassa **ID** va **TEST KEY** (sandbox paroli).
2. Demoni ommaviy HTTPS manzilga joylang (masalan `https://uzpay-test.<domen>`), env:
   ```
   PAYME_MERCHANT_ID=<kassa ID>
   PAYME_KEY=<TEST KEY>
   PAYME_TEST=1
   DJANGO_ALLOWED_HOSTS=uzpay-test.<domen>
   DJANGO_SECRET_KEY=<tasodifiy satr>
   ```
   `gunicorn demo.wsgi` + nginx yetarli. Payme so'rovlari 185.234.113.1–15 manzillaridan keladi.
3. Kassa sozlamalarida endpoint: `https://uzpay-test.<domen>/pay/payme/`,
   hisob maydoni (account): `order_id`.
4. Avval o'zingiz tekshiring:
   `python tools/payme_check.py https://uzpay-test.<domen>/pay/payme/ --key <TEST KEY> --orders ... --amount 1000`
5. **test.paycom.uz** sandbox'ida kassani tanlang, `create_orders` bilan yaratilgan buyurtma raqami va
   summasini kiriting va barcha testlarni ishga tushiring.
6. Hammasi yashil bo'lsa, demodagi «Payme orqali to'lash» tugmasi bilan sandbox kartasida to'lab ko'ring.

Ishlab chiqarishga o'tishda `PAYME_KEY` ni haqiqiy **KEY** ga almashtiring va `PAYME_TEST=0` qiling.
