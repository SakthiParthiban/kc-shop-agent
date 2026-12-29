"""
shopify_live.py - live product data from the Shopify Storefront API.

Every call asks Shopify directly, so price and stock are current.
Works without a token. Optional env vars:
  SHOPIFY_DOMAIN                    default: qbrxpa-wb.myshopify.com
  SHOPIFY_STOREFRONT_PRIVATE_TOKEN  recommended for production traffic
"""
import os
import time

import requests

DOMAIN = os.getenv("SHOPIFY_DOMAIN", "qbrxpa-wb.myshopify.com")
TOKEN = os.getenv("SHOPIFY_STOREFRONT_PRIVATE_TOKEN")
ENDPOINT = f"https://{DOMAIN}/api/2026-10/graphql.json"
STORE_URL = "https://www.kchinnaduraiandco.com"

FIELDS = """
fragment P on Product {
  id title handle productType availableForSale
  featuredImage { url }
  priceRange { minVariantPrice { amount } }
  compareAtPriceRange { maxVariantPrice { amount } }
}
"""


def _query(query: str, variables: dict, fragment: str = FIELDS) -> dict:
    headers = {"Shopify-Storefront-Private-Token": TOKEN} if TOKEN else {}
    res = requests.post(ENDPOINT, json={"query": query + fragment, "variables": variables},
                        headers=headers, timeout=8)
    res.raise_for_status()
    body = res.json()
    if body.get("errors"):
        raise RuntimeError(f"Shopify error: {body['errors']}")
    return body["data"]


def _card(node: dict) -> dict:
    return {
        "id": int(node["id"].rsplit("/", 1)[-1]),
        "title": node["title"],
        "category": node.get("productType") or "Uncategorized",
        "available": node["availableForSale"],
        "price": float(node["priceRange"]["minVariantPrice"]["amount"]),
        "compare_at_price": float(node["compareAtPriceRange"]["maxVariantPrice"]["amount"]),
        "image_url": (node.get("featuredImage") or {}).get("url", ""),
        "product_url": f"{STORE_URL}/products/{node['handle']}",
    }


def by_ids(ids: list) -> dict:
    """{product_id: live card}. Deleted or unpublished products are left out."""
    gids = [f"gid://shopify/Product/{i}" for i in ids]
    data = _query("query($ids: [ID!]!) { nodes(ids: $ids) { ... on Product { ...P } } }",
                  {"ids": gids})
    return {c["id"]: c for c in (_card(n) for n in data["nodes"] if n)}


_all_cache = (0.0, [])


def all_in_stock() -> list[dict]:
    """Whole in-stock catalogue, cached for 60 seconds (used for search and offers)."""
    global _all_cache
    if time.time() - _all_cache[0] < 60:
        return _all_cache[1]
    cards, cursor = [], None
    while True:
        page = _query("""
          query($after: String) {
            products(first: 50, after: $after, query: "available_for_sale:true") {
              nodes { ...P } pageInfo { hasNextPage endCursor }
            }
          }""", {"after": cursor})["products"]
        cards += [_card(n) for n in page["nodes"]]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
    _all_cache = (time.time(), cards)
    return cards