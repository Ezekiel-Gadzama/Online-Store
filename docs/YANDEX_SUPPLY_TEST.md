# Yandex supply test (cheapest digital product)

1. Put Gmail app password, alert address, and payment values in `.env` (see `.env.example`). Use card billing fields for US card checkout, or set `FULFILLMENT_PAYMENT_METHOD=opay` with `FULFILLMENT_OPAY_*` for Nigeria OPay Wallet on Eneba. Never commit that file.
2. Sync catalog links into the database:

```powershell
cd "C:\Users\ezeki\PycharmProjects\Online Store\backend"
python scripts\sync_supply_offers_from_catalog.py
python scripts\generate_product_fulfillment_docs.py
python scripts\publish_cheapest_digital_for_yandex_test.py
```

3. In Yandex Market, place a **test** order for the product the script printed (lowest supply price).
4. Start the worker (separate process):

```powershell
python -m app.supply.worker
```

5. The worker tries offers cheapest first (wallet, then card or OPay). If the bank or OPay shows 3-D Secure / OTP, it emails `FULFILLMENT_ALERT_EMAIL` and waits. Complete approval or OTP in the browser, then in Admin → Orders use the key icon → **Resume after 3-D Secure**.
6. When the key arrives at `FULFILLMENT_GMAIL_ADDRESS`, the worker sends it to Yandex `deliverDigitalGoods` and stores the same text on the order. Open it from the key icon. The buyer slip does not name the shop the key was bought from.
7. If every link fails, or the key email is still missing after 30 minutes, the worker emails the alert address and writes `backend/logs/supply_fulfillment.log`.

Ozon and Wildberries use the same job queue. Their delivery adapters return “not wired yet” until those marketplace APIs are connected; buying still runs.
