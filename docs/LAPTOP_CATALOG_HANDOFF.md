# Laptop handoff — product catalog (`products/`)

The full on-disk catalog is **not in git** (~40+ GB). GitHub only has scraper source, `scripts/product_scraper/config/`, and small `media/` uploads.

## New laptop (this machine)

After `git clone` / `git pull`, **`products/` is empty or missing** unless you copy it yourself. It is **not** on:

- This repo checkout alone  
- `%USERPROFILE%\Downloads`  
- `D:\` (or any other drive letter) unless **you** put it there  

The catalog must be copied from the **old laptop** (USB, LAN share, or Robocopy).

## On the old laptop (source)

```powershell
cd "C:\Users\<you>\PycharmProjects\Online Store"
.\scripts\transfer_laptop_catalog.ps1 -Direction Push -Destination "E:\online-store-handoff"
# or \\NEW-PC\Share\online-store-catalog
```

## On the new laptop (destination)

```powershell
cd "C:\Users\<you>\PycharmProjects\Online Store"
.\scripts\transfer_laptop_catalog.ps1 -Direction Pull -Source "E:\online-store-handoff"
```

Verify:

```powershell
(Get-ChildItem -Path ".\products" -Recurse -Filter product.json -ErrorAction SilentlyContinue | Measure-Object).Count
```

Expect thousands of `product.json` files under `products\Digital product\`.

Personal step-by-step (secrets, AdGuard, IDEs): keep **`NEW_LAPTOP_SETUP.md`** in your **Downloads** folder on each machine — that file is not in this repo.