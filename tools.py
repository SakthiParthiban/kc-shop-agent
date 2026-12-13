"""
tools.py
========
Python tools the Gemini agent can call (function calling).

IMPORTANT: Gemini reads each function's name, type hints and DOCSTRING to
decide when and how to call it. So keep the docstrings clear and accurate.

Tools:
  1. search_products(query, max_price, min_price)  -> products from catalog.db
  2. get_company_info(topic)                       -> policies / showrooms / brand
  3. get_human_support_options()                   -> WhatsApp / email / video call
  4. calculate_tailoring_cost(...)                 -> itemized tailoring charges
  5. book_video_call_lead(name, phone, interest)   -> saves lead + WhatsApp link

Quick test (needs catalog.db from sync_products.py):
    python tools.py
"""

import re
import sqlite3
from datetime import datetime, timedelta
from urllib.parse import quote

import knowledge_base as kb

DB_PATH = "catalog.db"
MAX_RESULTS = 5

# Words that carry no search meaning. Removed from the customer's query.
STOP_WORDS = {
    "a", "an", "the", "for", "in", "of", "and", "or", "to", "with", "me",
    "show", "need", "want", "under", "below", "above", "within", "around",
    "price", "budget", "rs", "inr", "best", "good", "some", "any",
}


# ----------------------------------------------------------------------------
# Helpers for search_products
# ----------------------------------------------------------------------------
def _clean_keyword(word: str) -> str:
    """Lowercase a word and turn simple plurals into singular ('sarees' -> 'saree')
    so it also matches product titles that use the singular form."""
    word = word.lower()
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def _split_keywords(query: str) -> list:
    """'Silk Sarees for wedding' -> ['silk', 'saree', 'wedding']"""
    words = re.findall(r"[a-zA-Z0-9]+", query or "")
    keywords = []
    for word in words:
        if word.lower() in STOP_WORDS:
            continue
        cleaned = _clean_keyword(word)
        if cleaned and cleaned not in keywords:
            keywords.append(cleaned)
    return keywords


def _escape_like(text: str) -> str:
    """Make '%' and '_' in a keyword safe inside a SQL LIKE pattern."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ----------------------------------------------------------------------------
# Tool 1: search_products
# ----------------------------------------------------------------------------
def search_products(query: str = "", max_price: float = 0, min_price: float = 0) -> list[dict]:
    """Search the live K. Chinnadurai & Co product catalog (in-stock items only).

    Use this whenever a customer asks to see, find, browse or buy products
    such as sarees, silk sarees, kids wear, dhotis or any clothing, or asks
    for products within a budget. NEVER invent products, prices or links:
    only recommend what this function returns.

    How matching works: the query is split into keywords. Every keyword must
    appear (case-insensitive) in the product title, category or tags.
    Inskirts and petticoats are automatically hidden from "saree" searches,
    unless the customer asked for them.

    Sorting: if max_price is given, results are sorted by price HIGHEST first
    (closest to the customer's budget). Otherwise they are sorted LOWEST
    price first. Always limited to 5 products.

    Args:
        query: What the customer is looking for, in English words, for example
            "silk saree", "bridal kanchipuram", "cotton saree". Leave empty to
            list the cheapest in-stock products. If the customer wrote in
            Thanglish, translate the product words to English first.
        max_price: Maximum price in Indian Rupees (₹). Only used when greater
            than 0. Example: 1500 for "under ₹1,500". Use 0 for no maximum.
        min_price: Minimum price in Indian Rupees (₹). Only used when greater
            than 0. Use 0 for no minimum.

    Returns:
        A list of up to 5 dictionaries. Each dictionary has:
        "title" (str), "price" (float, in ₹), "image_url" (str) and
        "product_url" (str, the Buy Now link). The list is empty if nothing
        matches. In that case tell the customer honestly, and offer to widen
        the budget or suggest Video Call Shopping on WhatsApp.
    """
    # Only in-stock products, always.
    sql = (
        "SELECT title, price, image_url, product_url "
        "FROM products WHERE available = 1 AND price IS NOT NULL"
    )
    params = []

    keywords = _split_keywords(query)

    # Every keyword must match title OR category OR tags.
    for keyword in keywords:
        pattern = f"%{_escape_like(keyword)}%"
        sql += (
            " AND (title LIKE ? ESCAPE '\\'"
            " OR category LIKE ? ESCAPE '\\'"
            " OR tags LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern])

    # Fix 1: a "saree" search should not return inskirts / petticoats,
    # unless the customer actually asked for them.
    asked_for_inskirt = any(k in ("inskirt", "petticoat") for k in keywords)
    if "saree" in keywords and not asked_for_inskirt:
        # COALESCE keeps rows whose category is NULL (a bare NOT LIKE on NULL
        # would silently drop them).
        sql += (
            " AND COALESCE(category, '') NOT LIKE '%inskirt%'"
            " AND COALESCE(title, '') NOT LIKE '%petticoat%'"
            " AND COALESCE(title, '') NOT LIKE '%inskirt%'"
        )

    if max_price and max_price > 0:
        sql += " AND price <= ?"
        params.append(float(max_price))

    if min_price and min_price > 0:
        sql += " AND price >= ?"
        params.append(float(min_price))

    # Fix 2: with a budget, show the items closest to it first (₹1,480 before
    # ₹300). Without a budget, keep the cheapest-first behaviour.
    if max_price and max_price > 0:
        sql += " ORDER BY price DESC LIMIT ?"
    else:
        sql += " ORDER BY price ASC LIMIT ?"
    params.append(MAX_RESULTS)

    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(sql, params).fetchall()

    return [
        {
            "title": title,
            "price": price,
            "image_url": image_url,
            "product_url": product_url,
        }
        for title, price, image_url, product_url in rows
    ]


# ----------------------------------------------------------------------------
# Offers and collections
# ----------------------------------------------------------------------------
MAX_OFFERS = 8


def get_offers() -> list[dict]:
    """Get the current offers: in-stock products that are discounted on the website.

    Use this whenever the customer asks about offers, deals, discounts or sale.
    An empty list means there are no offers right now; say so honestly.

    Returns:
        A list of dictionaries with "title", "price" (offer price in ₹),
        "compare_at_price" (original price), "image_url" and "product_url".
    """
    # Best discount in each category first, so the list is not all one saree type.
    sql = """
        SELECT title, price, compare_at_price, image_url, product_url FROM (
            SELECT *, ROW_NUMBER() OVER (
                PARTITION BY category ORDER BY 1.0 - price / compare_at_price DESC) AS rank
            FROM products
            WHERE available = 1 AND price > 0 AND compare_at_price > price
        )
        ORDER BY rank, 1.0 - price / compare_at_price DESC
        LIMIT ?
    """
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(sql, (MAX_OFFERS,)).fetchall()
    keys = ("title", "price", "compare_at_price", "image_url", "product_url")
    return [dict(zip(keys, row)) for row in rows]


def show_collections() -> list[dict]:
    """Get the website's main collections (categories), each with its page link.

    Use this when the customer wants to browse collections or categories, or
    asks what kinds of products are sold, without naming a product or budget.

    Returns:
        A list of dictionaries with "title" and "url".
    """
    return kb.COLLECTIONS


# ----------------------------------------------------------------------------
# Tool 2: get_company_info
# ----------------------------------------------------------------------------
def get_company_info(topic: str) -> str:
    """Get verified information about K. Chinnadurai & Co.

    Use this for any question about the store itself: brand history, shipping,
    free delivery, Cash on Delivery (COD), returns or exchange, showroom
    addresses and locations, contact details, or Video Call Shopping.
    Only repeat what this function returns. Never guess an address or policy.

    Args:
        topic: What the customer is asking about, in a few English words.
            Examples: "shipping", "cod", "returns", "exchange", "showrooms",
            "Chennai showroom", "address in Dindigul", "history", "founder",
            "video call", "contact", "whatsapp".

    Returns:
        Plain text with the verified answer. If the topic is not recognised,
        a short overview of the topics available is returned instead.
    """
    t = (topic or "").lower()

    # A specific city -> return only that showroom.
    for showroom in kb.SHOWROOMS:
        if showroom["city"].lower() in t:
            return kb.showroom_line(showroom)

    parts = []

    if any(w in t for w in ("ship", "deliver", "courier", "worldwide", "international")):
        parts.append("Shipping: " + kb.shipping_text())
    if any(w in t for w in ("cod", "cash")):
        parts.append("COD: " + kb.cod_text())
    if any(w in t for w in ("return", "exchange", "refund")):
        parts.append("Returns: " + kb.returns_text())
    # A plain "policy" / "policies" question -> all policies together
    # (only when nothing more specific, like shipping or returns, matched).
    general_policy = not parts and "polic" in t
    if general_policy:
        parts.extend([
            "Shipping: " + kb.shipping_text(),
            "COD: " + kb.cod_text(),
            "Returns: " + kb.returns_text(),
        ])
    if any(w in t for w in ("video", "live", "virtual")):
        parts.append("Video Call Shopping: " + kb.video_call_text())
    if any(w in t for w in ("contact", "email", "mail", "whatsapp", "phone", "call", "number", "support")):
        parts.append("Contact: " + kb.contact_text())
    if not general_policy and any(w in t for w in ("showroom", "branch", "store", "shop", "address", "location", "visit", "kadai", "where")):
        parts.append(kb.all_showrooms_text())
    if any(w in t for w in ("brand", "history", "about", "founder", "founded", "story", "heritage", "tharathin", "since", "year")):
        parts.append("About us: " + kb.brand_text())

    if parts:
        return "\n\n".join(parts)

    return (
        "I can share details on: brand history, shipping, Cash on Delivery, "
        "returns and exchange, showroom addresses (Eral, Tiruchendur, "
        "Thoothukudi, Chennai, Tirunelveli, Dindigul), contact details, and "
        "Video Call Shopping. Please ask about one of these."
    )


# ----------------------------------------------------------------------------
# Tool 3: get_human_support_options
# ----------------------------------------------------------------------------
def get_human_support_options() -> dict:
    """Get the ways a customer can talk to a real person at K. Chinnadurai & Co.

    Call this when the customer asks about bridal or wedding sarees, bulk or
    group orders, custom tailoring or customization, or has a budget above
    ₹5,000. Also call it when the customer asks to talk to a person, or when
    you cannot find a suitable product. Share the WhatsApp number and the
    Video Call Shopping option in your reply.

    Returns:
        A dictionary with:
        "whatsapp" (str): WhatsApp number.
        "email" (str): Support email address.
        "video_call_shopping" (dict): "name", "description" and "how_to_book".
        "recommended_for" (list[str]): Situations where this should be offered.
        "high_value_threshold" (int): Budget in ₹ above which it is recommended.
    """
    return {
        "whatsapp": kb.CONTACT["whatsapp"],
        "email": kb.CONTACT["email"],
        "video_call_shopping": {
            "name": kb.VIDEO_CALL_SHOPPING["name"],
            "description": kb.VIDEO_CALL_SHOPPING["description"],
            "how_to_book": kb.VIDEO_CALL_SHOPPING["how_to_book"],
        },
        "recommended_for": [
            "Bridal or wedding saree shopping",
            "Bulk or group orders",
            "Custom tailoring or customized orders",
            f"Budgets above ₹{kb.HIGH_VALUE_THRESHOLD:,}",
        ],
        "high_value_threshold": kb.HIGH_VALUE_THRESHOLD,
    }


# ----------------------------------------------------------------------------
# Tool 4: calculate_tailoring_cost   (rates from CLAUDE.md, section 4)
# ----------------------------------------------------------------------------
BLOUSE_RATES = {"regular": 500, "princess": 700}
INSKIRT_RATES = {
    "95": ("Cotton Inskirt 7 Part (95 cm)", 270),
    "100": ("Cotton Inskirt 7 Part (100 cm)", 290),
    "readymade": ("Ready-made Cotton Petticoat", 250),
}


def calculate_tailoring_cost(blouse_type: str = "none", zip_and_go: bool = False,
                             one_minute_saree: bool = False, fall_and_edge: bool = False,
                             padded: bool = False, inskirt_size: str = "none") -> dict:
    """Calculate the EXTRA tailoring charges (in Rupees) on top of the saree price.

    Use this for any question about blouse stitching, padding, Zip & Go,
    One Minute (ready-to-wear) saree, fall and edge, or inskirt cost. Never
    calculate these charges yourself.

    Args:
        blouse_type: "none", "regular" or "princess" (princess cut).
        zip_and_go: True for Zip & Go blouse stitching (needs a blouse_type).
        one_minute_saree: True for One Minute ready-to-wear saree stitching.
        fall_and_edge: True for fall and edge stitching.
        padded: True for a padded blouse (needs a blouse_type).
        inskirt_size: "none", "95", "100" (cotton 7 part, cm) or "readymade".

    Returns:
        "items" (list of {"name", "price"}), "total_extra_cost" (int, Rupees)
        and "notes" (list of str: choices that were NOT charged, and why).
    """
    items, notes = [], []

    def add(name, price):
        items.append({"name": name, "price": price})

    blouse = (blouse_type or "none").lower().strip()
    has_blouse = False
    for key, price in BLOUSE_RATES.items():
        if key in blouse:
            add(f"{key.title()} Cut Blouse Stitching" if key == "princess"
                else "Regular Blouse Stitching", price)
            has_blouse = True
            break
    if not has_blouse and blouse not in ("", "none"):
        notes.append(f"Unknown blouse type '{blouse_type}'. Choose regular or princess.")

    for wanted, name, price in (
        (padded, "Padded Option", 400),
        (zip_and_go, "Zip & Go Blouse Stitching", 300),
    ):
        if not wanted:
            continue
        if has_blouse:
            add(name, price)
        else:
            notes.append(f"{name} (+Rs.{price}) needs a blouse type: regular or princess.")

    if one_minute_saree:
        add("One Minute Ready-to-Wear Saree", 200)
    if fall_and_edge:
        add("Fall & Edge", 150)

    size = re.sub(r"cm|[^a-z0-9]", "", (inskirt_size or "none").lower())
    if size in INSKIRT_RATES:
        add(*INSKIRT_RATES[size])
    elif size not in ("", "none"):
        notes.append("Inskirt options are 95 cm, 100 cm or ready-made.")

    return {
        "items": items,
        "total_extra_cost": sum(item["price"] for item in items),
        "notes": notes,
    }


# ----------------------------------------------------------------------------
# Tool 5: book_video_call_lead
# ----------------------------------------------------------------------------
def book_video_call_lead(name: str, phone: str, interest: str) -> dict:
    """Save a Video Call Shopping callback request from a customer.

    Call this ONLY after the customer has given their own name and phone number
    and wants a video call or callback. Never guess or invent these values.

    Args:
        name: Customer's name.
        phone: Customer's phone number (10 digits, country code optional).
        interest: What they want to see, e.g. "bridal Kanchipuram sarees".

    Returns:
        On success: "success" True, "confirmation" (str) and "whatsapp_url"
        (str). On failure: "success" False and "error" (str).
    """
    name = (name or "").strip()
    interest = (interest or "").strip() or "Video Call Shopping"
    digits = re.sub(r"\D", "", phone or "")
    if not name or not 10 <= len(digits) <= 15:
        return {"success": False,
                "error": "Need the customer's name and a valid phone number."}

    now = datetime.now()
    recent = (now - timedelta(minutes=10)).isoformat(timespec="seconds")

    saved = True
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS leads ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                "phone TEXT NOT NULL, interest TEXT, created_at TEXT NOT NULL)"
            )
            # Skip duplicates (e.g. the agent retrying the same request).
            duplicate = conn.execute(
                "SELECT 1 FROM leads WHERE phone = ? AND interest = ? AND created_at >= ?",
                (digits, interest, recent),
            ).fetchone()
            if not duplicate:
                conn.execute(
                    "INSERT INTO leads (name, phone, interest, created_at) VALUES (?, ?, ?, ?)",
                    (name, digits, interest, now.isoformat(timespec="seconds")),
                )
    except sqlite3.Error:
        saved = False  # read-only disk on Vercel: still give the WhatsApp link

    message = (f"Vanakkam! I am {name} ({digits}). "
               f"I would like to book Video Call Shopping for: {interest}")
    return {
        "success": True,
        "confirmation": (f"Thank you {name}, your video call request is saved." if saved
                         else f"Thank you {name}, please send the WhatsApp message to confirm."),
        "whatsapp_url": f"https://wa.me/919488202320?text={quote(message)}",
    }


# ----------------------------------------------------------------------------
# Quick test:  python tools.py
# ----------------------------------------------------------------------------
if __name__ == "__main__":
    print("Test: silk sarees under ₹1,500\n")
    try:
        results = search_products(query="silk saree", max_price=1500)
    except sqlite3.OperationalError as error:
        print(f"Database error: {error}")
        print("Run `python sync_products.py` first to create catalog.db.")
        raise SystemExit(1)

    if not results:
        print("No in-stock silk sarees found under ₹1,500.")
    for i, product in enumerate(results, start=1):
        print(f"{i}. {product['title']}")
        print(f"   Price : ₹{product['price']:,.2f}")
        print(f"   Image : {product['image_url']}")
        print(f"   URL   : {product['product_url']}\n")

    print("-" * 60)
    print("get_company_info('shipping and cod'):")
    print(get_company_info("shipping and cod"))
    print("-" * 60)
    print("get_human_support_options():")
    print(get_human_support_options())