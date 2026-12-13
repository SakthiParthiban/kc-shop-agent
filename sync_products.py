"""
sync_products.py
================
Step 1 of the K. Chinnadurai & Co AI Shopping Agent.

What this script does:
  1. Fetches ALL live products from the Shopify store's public
     `/products.json` endpoint (page=1, 2, 3 ... until a page comes back empty).
  2. Cleans each product (strips HTML, picks lowest price, works out stock).
  3. Saves everything into a local SQLite database: `catalog.db`.
  4. Prints a short test report (total synced + 5 sample products).

Run it:
    pip install requests
    python sync_products.py

Re-running is safe: the table is fully refreshed each time, so products
that were removed from the store also disappear from catalog.db.
"""

import html
import json
import re
import sqlite3
import time
from datetime import datetime, timezone

import requests

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
STORE_URL = "https://kchinnaduraiandco.com"
PRODUCTS_ENDPOINT = f"{STORE_URL}/products.json"
DB_PATH = "catalog.db"

PAGE_SIZE = 250          # Shopify allows a maximum of 250 products per page
MAX_PAGES = 200          # Safety stop so we never loop forever
REQUEST_TIMEOUT = 30     # Seconds to wait for each request
MAX_RETRIES = 3          # Retry a failed page this many times
PAUSE_BETWEEN_PAGES = 0.5  # Be polite to the server

# A normal browser User-Agent, so the request is not blocked as a "bot".
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Accept-Language": "en-IN,en;q=0.9",
}


# ----------------------------------------------------------------------------
# Step A: Fetch products from Shopify (with pagination)
# ----------------------------------------------------------------------------
def fetch_page(session: requests.Session, page: int) -> list:
    """Download one page of products. Retries a few times if it fails."""
    params = {"limit": PAGE_SIZE, "page": page}

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = session.get(
                PRODUCTS_ENDPOINT,
                params=params,
                headers=HEADERS,
                timeout=REQUEST_TIMEOUT,
            )

            # 429 = "too many requests" -> wait a bit and try again
            if response.status_code == 429:
                wait = 2 * attempt
                print(f"  Rate limited on page {page}. Waiting {wait}s...")
                time.sleep(wait)
                continue

            response.raise_for_status()
            return response.json().get("products", [])

        except (requests.RequestException, ValueError) as error:
            print(f"  Page {page}, attempt {attempt}/{MAX_RETRIES} failed: {error}")
            if attempt == MAX_RETRIES:
                raise  # Give up: better to fail loudly than save a partial catalog
            time.sleep(2 * attempt)

    return []


def fetch_all_products() -> list:
    """Keep fetching page=1, 2, 3... until Shopify returns an empty page."""
    all_products = []
    seen_ids = set()  # Guards against a store that repeats its last page

    with requests.Session() as session:
        for page in range(1, MAX_PAGES + 1):
            print(f"Fetching page {page}...")
            products = fetch_page(session, page)

            if not products:  # Empty page = we reached the end
                print("  Empty page reached. Done fetching.")
                break

            new_products = [p for p in products if p["id"] not in seen_ids]
            if not new_products:  # Same products again = also the end
                print("  No new products on this page. Done fetching.")
                break

            for p in new_products:
                seen_ids.add(p["id"])
            all_products.extend(new_products)
            print(f"  Got {len(new_products)} products (total so far: {len(all_products)})")

            time.sleep(PAUSE_BETWEEN_PAGES)

    return all_products


# ----------------------------------------------------------------------------
# Step B: Clean / reshape each product into a flat row
# ----------------------------------------------------------------------------
def strip_html(raw_html: str) -> str:
    """Turn '<p>Pure <b>silk</b></p>' into 'Pure silk'."""
    if not raw_html:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw_html)       # remove tags
    text = html.unescape(text)                      # &amp; -> &
    return re.sub(r"\s+", " ", text).strip()        # tidy whitespace


def to_float(value):
    """Shopify sends prices as strings like '1499.00'. Convert safely."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def product_to_row(product: dict) -> dict:
    """Convert one raw Shopify product into one flat row for our database."""
    variants = product.get("variants", [])
    images = product.get("images", [])

    # Price = the lowest variant price (what the store shows as "From ₹X")
    prices = [to_float(v.get("price")) for v in variants]
    prices = [p for p in prices if p is not None]
    price = min(prices) if prices else None

    # Compare-at price = the original price before discount (if any)
    compare_prices = [to_float(v.get("compare_at_price")) for v in variants]
    compare_prices = [p for p in compare_prices if p]
    compare_at_price = max(compare_prices) if compare_prices else None

    # In stock if ANY variant is available
    available = 1 if any(v.get("available") for v in variants) else 0

    # Tags can be a list (products.json) or a comma string. Normalise to text.
    tags = product.get("tags", [])
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]

    handle = product.get("handle", "")

    return {
        "id": product["id"],
        "title": product.get("title", ""),
        "handle": handle,
        "category": product.get("product_type", "") or "Uncategorized",
        "vendor": product.get("vendor", ""),
        "tags": ", ".join(tags),
        "description": strip_html(product.get("body_html", "")),
        "price": price,
        "compare_at_price": compare_at_price,
        "available": available,
        "image_url": images[0]["src"] if images else "",
        "product_url": f"{STORE_URL}/products/{handle}",
        # Keep variant details (sizes/colours/stock per variant) as JSON text
        "variants_json": json.dumps(
            [
                {
                    "id": v.get("id"),
                    "title": v.get("title"),
                    "sku": v.get("sku"),
                    "price": to_float(v.get("price")),
                    "available": bool(v.get("available")),
                }
                for v in variants
            ],
            ensure_ascii=False,
        ),
        "created_at": product.get("created_at", ""),
        "updated_at": product.get("updated_at", ""),
        "synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


# ----------------------------------------------------------------------------
# Step C: Save into SQLite
# ----------------------------------------------------------------------------
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS products (
    id               INTEGER PRIMARY KEY,
    title            TEXT NOT NULL,
    handle           TEXT,
    category         TEXT,
    vendor           TEXT,
    tags             TEXT,
    description      TEXT,
    price            REAL,
    compare_at_price REAL,
    available        INTEGER NOT NULL DEFAULT 0,   -- 1 = in stock, 0 = sold out
    image_url        TEXT,
    product_url      TEXT,
    variants_json    TEXT,
    created_at       TEXT,
    updated_at       TEXT,
    synced_at        TEXT
);
"""

# Indexes make the agent's price / category / stock filters fast.
CREATE_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_products_price     ON products(price);",
    "CREATE INDEX IF NOT EXISTS idx_products_category  ON products(category);",
    "CREATE INDEX IF NOT EXISTS idx_products_available ON products(available);",
]

INSERT_SQL = """
INSERT OR REPLACE INTO products (
    id, title, handle, category, vendor, tags, description, price,
    compare_at_price, available, image_url, product_url, variants_json,
    created_at, updated_at, synced_at
) VALUES (
    :id, :title, :handle, :category, :vendor, :tags, :description, :price,
    :compare_at_price, :available, :image_url, :product_url, :variants_json,
    :created_at, :updated_at, :synced_at
);
"""


def save_to_database(rows: list) -> None:
    """Replace the whole catalog with the freshly fetched rows."""
    with sqlite3.connect(DB_PATH) as conn:  # 'with' = auto commit / rollback
        conn.execute(CREATE_TABLE_SQL)
        for statement in CREATE_INDEXES_SQL:
            conn.execute(statement)

        # Full refresh inside one transaction: if anything fails, the old
        # catalog stays untouched.
        conn.execute("DELETE FROM products;")
        conn.executemany(INSERT_SQL, rows)


# ----------------------------------------------------------------------------
# Step D: Test print
# ----------------------------------------------------------------------------
def print_test_report() -> None:
    """Read back from catalog.db to prove the sync really worked."""
    with sqlite3.connect(DB_PATH) as conn:
        total = conn.execute("SELECT COUNT(*) FROM products;").fetchone()[0]
        in_stock = conn.execute(
            "SELECT COUNT(*) FROM products WHERE available = 1;"
        ).fetchone()[0]
        samples = conn.execute(
            "SELECT title, price, available, product_url FROM products LIMIT 5;"
        ).fetchall()

    print("\n" + "=" * 60)
    print(f"SYNC COMPLETE: {total} products saved to {DB_PATH}")
    print(f"  In stock: {in_stock} | Sold out: {total - in_stock}")
    print("=" * 60)
    print("5 sample products:\n")

    for i, (title, price, available, url) in enumerate(samples, start=1):
        price_text = f"₹{price:,.2f}" if price is not None else "N/A"
        stock_text = "In Stock" if available else "Sold Out"
        print(f"{i}. {title}")
        print(f"   Price : {price_text}")
        print(f"   Stock : {stock_text}")
        print(f"   URL   : {url}\n")


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main() -> None:
    print(f"Syncing products from {STORE_URL} ...\n")
    raw_products = fetch_all_products()

    if not raw_products:
        # Don't wipe a good catalog if the fetch returned nothing.
        print("No products fetched. catalog.db was NOT changed.")
        return

    rows = [product_to_row(p) for p in raw_products]
    save_to_database(rows)
    print_test_report()


if __name__ == "__main__":
    main()