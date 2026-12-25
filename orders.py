"""
orders.py - customer order status from the Shopify Admin API (read only).

How it is used: the chat shows a small form (order number + last 4 digits of
the phone on the order). api.py calls lookup() and shows the result. The AI
(Gemini) never sees the order number or phone, and nothing here is saved.

Env vars (set on Vercel and in .env, never in the frontend):
  SHOPIFY_DOMAIN               e.g. qbrxpa-wb.myshopify.com (already used by shopify_live.py)
  SHOPIFY_ADMIN_TOKEN          Admin API access token (scope: read_orders), OR
  SHOPIFY_CLIENT_ID +          Dev Dashboard app: a token is fetched automatically
  SHOPIFY_CLIENT_SECRET        (client credentials) and refreshed before it expires
  SHOPIFY_ADMIN_API_VERSION    optional, default 2026-10

lookup() returns one of:
  {"status": "ok", "order": {...}}        details match
  {"status": "not_found"}                 wrong number OR wrong phone (same answer on purpose)
  {"status": "unavailable"}               token missing or Shopify error
"""
import logging
import os
import re
import time

import requests

import shopify_live

log = logging.getLogger("orders")

VERSION = os.getenv("SHOPIFY_ADMIN_API_VERSION", "2026-10")
ENDPOINT = f"https://{shopify_live.DOMAIN}/admin/api/{VERSION}/graphql.json"

QUERY = """
query($q: String!) {
  orders(first: 5, query: $q) {
    nodes {
      name
      createdAt
      cancelledAt
      phone
      shippingAddress { phone }
      billingAddress { phone }
      displayFinancialStatus
      displayFulfillmentStatus
      paymentGatewayNames
      currentTotalPriceSet { shopMoney { amount } }
      lineItems(first: 20) { nodes { title quantity discountedTotalSet { shopMoney { amount } } } }
      fulfillments(first: 5) {
        displayStatus
        deliveredAt
        estimatedDeliveryAt
        trackingInfo { company number url }
      }
    }
  }
}
"""

_token = {"value": "", "expires": 0.0}


def _access_token() -> str:
    """Static token if set, else a Dev Dashboard client-credentials token (cached)."""
    static = os.getenv("SHOPIFY_ADMIN_TOKEN", "").strip()
    if static:
        return static
    client_id, secret = os.getenv("SHOPIFY_CLIENT_ID", ""), os.getenv("SHOPIFY_CLIENT_SECRET", "")
    if not client_id or not secret:
        return ""
    if _token["value"] and time.time() < _token["expires"] - 300:
        return _token["value"]
    res = requests.post(
        f"https://{shopify_live.DOMAIN}/admin/oauth/access_token",
        data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": secret},
        timeout=8)
    res.raise_for_status()
    body = res.json()
    _token.update(value=body["access_token"], expires=time.time() + int(body.get("expires_in", 3600)))
    return _token["value"]


def configured() -> bool:
    return bool(os.getenv("SHOPIFY_ADMIN_TOKEN") or
                (os.getenv("SHOPIFY_CLIENT_ID") and os.getenv("SHOPIFY_CLIENT_SECRET")))


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text or "")


def _stage(order: dict) -> str:
    """cancelled | returned | placed | partial | shipped | out_for_delivery | delivered"""
    if order.get("cancelledAt"):
        return "cancelled"
    fulfillment = order.get("displayFulfillmentStatus") or ""
    if fulfillment == "RESTOCKED":
        return "returned"
    shipments = [f.get("displayStatus") or "" for f in order.get("fulfillments") or []]
    if shipments and all(s == "DELIVERED" for s in shipments) and fulfillment == "FULFILLED":
        return "delivered"
    if "OUT_FOR_DELIVERY" in shipments:
        return "out_for_delivery"
    if fulfillment == "FULFILLED":
        return "shipped"
    if fulfillment == "PARTIALLY_FULFILLED":
        return "partial"
    return "placed"


def _payment(order: dict) -> str:
    gateways = " ".join(order.get("paymentGatewayNames") or []).lower()
    financial = order.get("displayFinancialStatus") or ""
    if financial in ("PAID", "PARTIALLY_REFUNDED"):
        return "Paid"
    if financial == "REFUNDED":
        return "Refunded"
    if "cash" in gateways or "cod" in gateways:
        return "Cash on Delivery"
    return "Payment pending" if financial in ("PENDING", "AUTHORIZED") else financial.title()


def _amount(money_set: dict | None) -> float | None:
    amount = ((money_set or {}).get("shopMoney") or {}).get("amount")
    return float(amount) if amount is not None else None


def _public(order: dict) -> dict:
    """Only what the customer needs. No address, phone or e-mail."""
    tracking = []
    for f in order.get("fulfillments") or []:
        for t in f.get("trackingInfo") or []:
            url = t.get("url") or ""
            tracking.append({"company": t.get("company") or "", "number": t.get("number") or "",
                             "url": url if url.startswith(("https://", "http://")) else ""})
    estimates = [f.get("estimatedDeliveryAt") for f in order.get("fulfillments") or [] if f.get("estimatedDeliveryAt")]
    delivered = [f.get("deliveredAt") for f in order.get("fulfillments") or [] if f.get("deliveredAt")]
    return {
        "name": order.get("name"),
        "placed_at": order.get("createdAt"),
        "stage": _stage(order),
        "payment": _payment(order),
        "items": [{"title": i["title"], "qty": i["quantity"], "price": _amount(i.get("discountedTotalSet"))}
                  for i in order["lineItems"]["nodes"]],
        "total": _amount(order.get("currentTotalPriceSet")),
        "tracking": tracking,
        "estimated_delivery": min(estimates) if estimates else None,
        "delivered_at": max(delivered) if delivered else None,
    }


def lookup(order_number: str, phone: str) -> dict:
    """Find the order and check that the last 4 phone digits match."""
    number, last4 = _digits(order_number), _digits(phone)[-4:]
    if not number or len(last4) < 4:
        return {"status": "not_found"}
    try:
        token = _access_token()
        if not token:
            return {"status": "unavailable"}
        res = requests.post(ENDPOINT, json={"query": QUERY, "variables": {"q": f"name:{number}"}},
                            headers={"X-Shopify-Access-Token": token}, timeout=8)
        res.raise_for_status()
        body = res.json()
        if body.get("errors"):
            raise RuntimeError(f"Shopify error: {body['errors']}")
        for order in body["data"]["orders"]["nodes"]:
            if _digits(order.get("name")) != number:
                continue  # search is fuzzy; the number must match exactly
            phones = [order.get("phone"), (order.get("shippingAddress") or {}).get("phone"),
                      (order.get("billingAddress") or {}).get("phone")]
            if any(_digits(p)[-4:] == last4 for p in phones if p):
                return {"status": "ok", "order": _public(order)}
        return {"status": "not_found"}
    except Exception:
        log.exception("order lookup failed")  # no order number or phone in the log
        return {"status": "unavailable"}