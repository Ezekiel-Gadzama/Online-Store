# AdGuard split tunnel for supply shops

Harvest and automatic checkout use Chrome with `CHROME_PROXY=http://127.0.0.1:8118` (AdGuard HTTP proxy). Route these sites through that proxy so the browser egress is the VPN exit, not the local ISP.

Add each host in AdGuard VPN → split tunneling / exclusions so traffic is sent **through** the VPN (the app’s “proxy these sites” list), not left on the direct route:

- signin.rockstargames.com
- store.rockstargames.com
- g2a.com
- loaded.com
- nuuvem.com
- recharge.com
- play-asia.com
- difmark.com
- hrkgame.com
- eneba.com
- startselect.com
- cjs-cdkeys.com
- instant-gaming.com
- mmoga.com
- seagm.com
- offgamers.com
- gg.deals
- gameflip.com
- store.steampowered.com

After the routes are on, resume shops that are still under 500 listings:

```powershell
cd "C:\Users\ezeki\PycharmProjects\Online Store\scripts\product_scraper"
$env:CHROME_PROXY = "http://127.0.0.1:8118"
python -u dev\harvest_per_shop_supervisor.py
```

The supervisor only starts shops that still need listings. Do not start a second copy while one is running.
