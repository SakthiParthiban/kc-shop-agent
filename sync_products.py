"""
sync_products.py
================
Step 1 of the K. Chinnadurai & Co AI Shopping Agent.

What this script does:
  1. Fetches all products from the Shopify Storefront API (same as shopify_live.py).
  2. Cleans each product and saves it into `catalog.db`.
  3. Prints a short test report.

Run it:
    python sync_products.py
"""

import html
import json
import re
import sqlite3
from datetime import datetime, timezone

import shopify_live

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
STORE_URL = "https://kchinnaduraiandco.com"
DB_PATH = "catalog.db"


# ----------------------------------------------------------------------------
# Step A: Fetch products from Shopify (with pagination)
# ----------------------------------------------------------------------------
QUERY = """
query($after: String) {
  products(first: 20, after: $after) {
    pageInfo { hasNextPage endCursor }
    nodes {
      id title handle productType vendor description createdAt updatedAt
      featuredImage { url }
      variants(first: 10) {
        nodes { id title sku availableForSale price { amount } compareAtPrice { amount } }
      }
    }
  }
}
"""


def number(gid: str) -> int:
    """'gid://shopify/Product/123' -> 123"""
    return int(gid.rsplit("/", 1)[-1])


def old_tags() -> dict:
    """Tags need an access token, so keep the ones already saved."""
    try:
        with sqlite3.connect(DB_PATH) as conn:
            return dict(conn.execute("SELECT id, tags FROM products"))
    except sqlite3.Error:
        return {}


def fetch_all_products() -> list:
    """All products from the Storefront API, in the shape product_to_row expects.
    Any error stops the script, so a half list never replaces the catalogue."""
    tags, products, cursor = old_tags(), [], None
    while True:
        page = shopify_live._query(QUERY, {"after": cursor}, fragment="")["products"]
        for p in page["nodes"]:
            pid = number(p["id"])
            image = p.get("featuredImage")
            products.append({
                "id": pid,
                "title": p["title"],
                "handle": p["handle"],
                "product_type": p["productType"],
                "vendor": p["vendor"],
                "tags": tags.get(pid) or "",
                "body_html": p["description"],
                "created_at": p["createdAt"],
                "updated_at": p["updatedAt"],
                "images": [{"src": image["url"]}] if image else [],
                "variants": [{
                    "id": number(v["id"]),
                    "title": v["title"],
                    "sku": v["sku"],
                    "available": v["availableForSale"],
                    "price": v["price"]["amount"],
                    "compare_at_price": (v.get("compareAtPrice") or {}).get("amount"),
                } for v in p["variants"]["nodes"]],
            })
        print(f"  Total so far: {len(products)}")
        if not page["pageInfo"]["hasNextPage"]:
            return products
        cursor = page["pageInfo"]["endCursor"]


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