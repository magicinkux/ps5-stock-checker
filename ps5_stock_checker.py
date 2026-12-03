#!/usr/bin/env python3
"""
PS5 Pro stock checker - alerts only, no auto-buying.

Every few minutes it loads each product page you list, decides whether the
item looks in stock, and sends a push notification to your phone (via the
free ntfy app) when something flips from out of stock to in stock.
You still check out yourself.

Setup and usage: see README.md
"""

import json
import os
import random
import re
import sys
import time
import urllib.request
from datetime import datetime

# ---------------------------------------------------------------------------
# CONFIG - edit these
# ---------------------------------------------------------------------------

# Pick a hard-to-guess topic name, then subscribe to the same name in the
# ntfy app on your phone. Anyone who knows the name can read the alerts.
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "ji-ps5pro-CHANGE-ME-4821")

# Product pages to watch. Open each PS5 Pro page in your browser and paste
# its address here. Delete any you don't want.
PRODUCTS = {
    "PlayStation Direct": "https://direct.playstation.com/en-us/buy-consoles/playstation5-pro-console",
    "Walmart": "https://www.walmart.com/ip/PLAYSTATION-PS5-PRO-CONSOLE/11839818124",
    "Lenovo": "https://www.lenovo.com/us/en/p/accessories-and-software/game-consoles/gaming-consoles_gaming-consoles/78814903",
    "GameStop": "https://www.gamestop.com/consoles-hardware/playstation-5/consoles/products/sony-playstation-5-pro-console/416188.html",
}

# Minutes between checks. Keep it at 3 or more: checking more often won't
# help much and can get your connection blocked by the stores.
CHECK_EVERY_MINUTES = 5

# Ignore listings above this price (skips marked-up third-party sellers).
# Set to None to disable.
MAX_PRICE = 950

# ---------------------------------------------------------------------------

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

IN_STOCK_PHRASES = ["add to cart", "ship it", "pick it up", "buy now"]
OUT_PHRASES = [
    "sold out", "out of stock", "currently unavailable", "coming soon",
    "not available", "check stores", "notify me", "available soon",
    "temporarily unavailable",
]


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def find_price(html):
    m = re.search(r'"price"\s*:\s*"?(\d{2,4}(?:\.\d{2})?)', html)
    return float(m.group(1)) if m else None


def check_walmart(html):
    """Read Walmart's embedded product data. Returns (status, price)."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return "unknown", None
    try:
        p = json.loads(m.group(1))["props"]["pageProps"]["initialData"]["data"]["product"]
    except (KeyError, TypeError, ValueError):
        return "unknown", None
    price = ((p.get("priceInfo") or {}).get("currentPrice") or {}).get("price")
    status = "in" if p.get("availabilityStatus") == "IN_STOCK" else "out"
    return status, price


def check(html):
    """Return 'in', 'out' or 'unknown'."""
    # 1) Structured product data many stores embed for search engines.
    avail = re.findall(r'schema\.org/(InStock|OutOfStock|SoldOut|PreOrder|BackOrder)', html)
    if avail:
        return "in" if "InStock" in avail else "out"

    # 2) Fall back to button / label text.
    text = re.sub(r"<[^>]+>", " ", html).lower()
    if any(p in text for p in OUT_PHRASES) and not any(p in text for p in IN_STOCK_PHRASES):
        return "out"
    if any(p in text for p in IN_STOCK_PHRASES) and not any(p in text for p in OUT_PHRASES):
        return "in"
    return "unknown"


def notify(title, message, url=None, priority="urgent"):
    headers = {"Title": title, "Priority": priority, "Tags": "video_game"}
    if url:
        headers["Click"] = url
    req = urllib.request.Request(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=15)
    except Exception as e:
        log(f"Couldn't send notification: {e}")


def check_store(name, url):
    """Check one store. Returns 'in', 'out' or 'unknown'; logs the result."""
    try:
        html = fetch(url)
        if "walmart.com" in url:
            status, price = check_walmart(html)
        else:
            status, price = check(html), find_price(html)
        if status == "in" and MAX_PRICE and price and price > MAX_PRICE:
            log(f"{name}: listed at ${price:.0f}, above your max - ignoring")
            return "out", price
        log(f"{name}: {status}" + (f" (${price:.2f})" if price else ""))
        return status, price
    except urllib.error.HTTPError as e:
        # Blocked or page moved: report it, don't try to get around it.
        log(f"{name}: couldn't check (HTTP {e.code})")
    except Exception as e:
        log(f"{name}: couldn't check ({e.__class__.__name__})")
    return "unknown", None


def alert(name, url, price):
    p = f" at ${price:.2f}" if price else ""
    notify(f"PS5 Pro in stock: {name}", f"Looks available{p}. Tap to open.", url)


def main():
    products = {k: v for k, v in PRODUCTS.items() if v.startswith("http")}
    if not products:
        sys.exit("Add at least one product URL in the CONFIG section.")
    if "CHANGE-ME" in NTFY_TOPIC:
        sys.exit("Set your own NTFY_TOPIC first.")

    if "--test" in sys.argv:
        notify("Test alert", "Your PS5 Pro checker can reach your phone.", priority="default")
        log("Test notification sent.")
        return

    if "--once" in sys.argv:
        # One pass, used by the scheduled GitHub job. Alerts on every run that
        # finds stock, so you keep getting nudged until it sells out.
        for name, url in products.items():
            status, price = check_store(name, url)
            if status == "in":
                alert(name, url, price)
            time.sleep(random.uniform(2, 5))
        return

    log(f"Watching {len(products)} store(s) every {CHECK_EVERY_MINUTES} min. Ctrl+C to stop.")
    last = {name: None for name in products}
    while True:
        for name, url in products.items():
            status, price = check_store(name, url)
            if status == "in" and last[name] != "in":
                alert(name, url, price)
            last[name] = status
            time.sleep(random.uniform(2, 5))
        time.sleep(CHECK_EVERY_MINUTES * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Stopped.")
