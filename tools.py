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
from urllib.parse import quote

import knowledge_base as kb
import shopify_live
import store

DB_PATH = "catalog.db"
MAX_RESULTS = 4   # cards shown at once
MAX_POOL = 12     # the rest waits behind "See more"

# Words that carry no search meaning. Removed from the customer's query.
STOP_WORDS = {
    "a", "an", "the", "for", "in", "of", "and", "or", "to", "with", "me",
    "show", "need", "want", "under", "below", "above", "within", "around",
    "price", "budget", "rs", "inr", "best", "good", "some", "any",
    "high", "highest", "low", "lowest", "costly", "expensive", "cheap", "cheapest",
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
# The customer's own words decide the product type, not only the AI's query.
# ----------------------------------------------------------------------------
SAREE_WORDS = re.compile(
    r"saree|\bsari(s)?\b|pudavai|podavai|\bselai|seelai|சேலை|சேலைகள்|புடவை|साड़ी|साड़ि|साडी|చీర|സാരി", re.I)
SILK_WORDS = re.compile(r"silk|\bpattu\b|சில்க்|பட்டு|सिल्क|रेशम|సిల్క్|పట్టు|സിൽക്ക്|പട്ടു", re.I)
OTHER_WORDS = re.compile(
    r"frock|pavadai|chudi|churidar|lehenga|midi|palazzo|plazzo|dhavani|half|dress|kids|girl|"
    r"inskirt|petticoat|jewel|watch|bag|பாவாடை|சுடி|தாவணி|குழந்தை", re.I)


BOY_WORDS = re.compile(r"\bboys?\b|\bson\b|\bpaiy?an|\bpayyan|பையன்|மகன்", re.I)


def enforce_query(query: str, message: str) -> str:
    """'silk' for a customer who asked for silk sarees -> 'silk saree'."""
    words = []
    for w in _split_keywords(query):
        if w in ("sari", "pudavai", "podavai", "selai", "seelai"):
            w = "saree"
        elif w == "pattu" and "pavadai" not in (query or "").lower():
            w = "silk"
        if w not in words:
            words.append(w)
    said = (message or "").split("Customer's message:")[-1]
    # Keep "kids" and the age even if the AI dropped them from its query.
    if re.search(r"\bkids?\b|\bchild|\bgirl|\bbaby|kuzhandh?ai|kulandh?ai|குழந்தை", said, re.I):
        if not KIDS_WORDS & set(words):
            words.append("kid")
    # We stock girls' wear only, so never drop the fact that it is for a boy.
    if BOY_WORDS.search(said) and "boy" not in words:
        words.append("boy")
    age = _age(said)
    if 0 < age <= 14 and not _age(" ".join(words)):
        words += [str(age), "year"]
    if not OTHER_WORDS.search(f"{said} {' '.join(words)}"):
        wants_silk = bool(SILK_WORDS.search(said))
        if SAREE_WORDS.search(said) or wants_silk or words in (["silk"], ["cotton"]):
            if wants_silk and "silk" not in words:
                words.append("silk")
            if "saree" not in words:
                words.append("saree")
    return " ".join(words)


# ----------------------------------------------------------------------------
# Strict matching: decided by title and category only. Never by description.
# ----------------------------------------------------------------------------
HALF_SAREE = r"half[\s-]*sar(ee|i)s?|\bd?h?aa?vani\b|\bvoni\b"
NOT_A_SAREE = HALF_SAREE + r"|frock|inskirt|petticoat|skirt"

# Product tags are not used: Shopify needs an access token to read them.
# (words in the query, words the product must have, words it must not have)
PRODUCT_TYPES = [
    (r"inskirt|petticoat", r"inskirt|petticoat", None),
    (HALF_SAREE, HALF_SAREE, r"frock|inskirt|petticoat"),
    (r"frock", r"frock", None),
    (r"watch(es)?", r"watch", None),
    (r"backpacks?|\bbags?\b", r"backpack|\bbag", None),
    (r"jewel\w*", r"jewel", None),
    (r"sar(ee|i)s?", r"sar(ee|i)", NOT_A_SAREE),
]
FILLER_WORDS = {"wear", "dress", "collection", "new", "latest", "item", "product", "model"}
SYNONYMS = {w: {"girl", "kid", "baby"} for w in ("kid", "girl", "baby", "children", "child")}


# Occasion / feel words that titles rarely carry: never a reason to return nothing.
SOFT_WORDS = {"comfortable", "comfort", "pongal", "diwali", "festival", "simple", "trending",
              "traditional", "lightweight", "daily", "office", "marriage", "wedding", "bridal",
              "engagement", "reception", "farewell", "function"}
ALIASES = {"check": "checkered", "checks": "checkered", "checked": "checkered"}


def _body_text(title: str) -> str:
    """Title words for the saree's own colour: border and pallu colours removed."""
    parts = title.lower().split("|")[:2]
    if len(parts) > 1:
        parts[1] = parts[1].split(" with ")[0]
    shade = "|".join(COLOURS | {"gold", "silver", "zari", "contrast"})
    return re.sub(rf"\b(?:(?:{shade})\s+)+(?:floral\s+|woven\s+)?(?:border|pallu)\b", " ", " ".join(parts))


def _matches(product: dict, keywords: list) -> bool:
    """True only if the product is the asked type AND has every other word."""
    name = f"{product['category']} {product['title']}".lower()
    rest = " ".join(keywords)
    for asked, must, must_not in PRODUCT_TYPES:
        if re.search(asked, rest):
            if not re.search(must, name) or (must_not and re.search(must_not, name)):
                return False
            rest = re.sub(rf"\w*(?:{asked})\w*", " ", rest)
            break
    words = {ALIASES.get(w, w) for w in _split_keywords(name)}
    body = set(_split_keywords(_body_text(product["title"])))
    return all((body if w in COLOURS and not {"border", "pallu"} & set(rest.split()) else words) & SYNONYMS.get(w, {ALIASES.get(w, w)})
               for w in rest.split() if w not in FILLER_WORDS | SOFT_WORDS)


# ----------------------------------------------------------------------------
# Kids wear: customers say "10 years kids birthday dress", but titles never
# contain all those words. So kids searches are matched by section instead.
# ----------------------------------------------------------------------------
KIDS_WORDS = {"kid", "child", "children", "girl", "baby"}
KIDS_ITEM = r"girl|\bkids?\b|frock|pavadai"
NOT_CLOTHING = r"backpack|\bbag|watch|jewel|inskirt|petticoat"
KIDS_TYPES = {
    "frock": "frock", "midi": "midi", "sharara": "sharara", "western": "western",
    "pavadai": "pavadai", "lehenga": "lehenga", "palazzo": "pala?zzo|plazzo",
    "plazzo": "pala?zzo|plazzo", "dungaree": "dungar?ee", "skirt": "skirt",
    "anarkali": "anarkali",
}
COLOURS = {"red", "pink", "blue", "green", "yellow", "purple", "white", "black",
           "cream", "ivory", "wine", "maroon", "orange", "navy", "brown", "lavender",
           "mustard", "teal", "olive"}
PARTY = r"birthday|party|festive"


def _age(query: str) -> int:
    """'10 years old' / '10 vayasu' -> 10, otherwise 0."""
    m = re.search(r"\b(\d{1,2})\s*-?\s*(?:years?|yrs?|vayas\w*|age)\b|\bage\s*(\d{1,2})\b",
                  query or "", re.I)
    return int(m.group(1) or m.group(2)) if m else 0


def _search_kids(keywords: list, age: int, products: list) -> list:
    types = [KIDS_TYPES[w] for w in keywords if w in KIDS_TYPES]
    colours = [w for w in keywords if w in COLOURS]
    found = []
    for p in products:
        name = f"{p['category']} {p['title']}".lower()
        if p["category"].lower() == "half sarees":
            continue  # adult free size, though the title says "Pavadai Davani"
        if not re.search(KIDS_ITEM, name) or re.search(NOT_CLOTHING, name):
            continue
        if types and not any(re.search(t, name) for t in types):
            continue
        if colours and not any(re.search(rf"\b{c}\b", name) for c in colours):
            continue
        years = re.search(r"(\d+)\s*[–-]\s*(\d+)\s*years", name)
        if age and years and not int(years.group(1)) <= age <= int(years.group(2)):
            continue  # e.g. a 1-3 years baby frock for a 10 year old
        found.append(p)
    return found


# ----------------------------------------------------------------------------
# Tool 1: search_products
# ----------------------------------------------------------------------------
def search_products(query: str = "", max_price: float = 0, min_price: float = 0,
                    page: int = 1, sort: str = "", near_price: float = 0) -> list[dict]:
    """Search the live K. Chinnadurai & Co product catalog (in-stock items only).

    Use this whenever a customer asks to see, find, browse or buy products
    such as sarees, silk sarees, kids wear or any clothing, or asks
    for products within a budget. NEVER invent products, prices or links:
    only recommend what this function returns.

    How matching works: the product type in the query (saree, half saree,
    frock, inskirt, watch, bag, jewellery) must match the product, and every
    other word must appear in its title or category. "saree" does not
    include half sarees, frocks or inskirts.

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
        sort: "price_high" when the customer asks for the highest, costliest,
            most expensive or premium ones. "price_low" for the lowest or
            cheapest. Otherwise leave empty.
        near_price: When the customer says a price "around", "about" or
            "something" (for example "850 something"), put 850 here, not in
            max_price. Results closest to that price come first.
        page: 1 first. Use 2, 3... with the same query when the customer asks
            for more options.

    Returns:
        A list of up to 4 dictionaries. Each dictionary has:
        "title" (str), "price" (float, in ₹), "image_url" (str) and
        "product_url" (str, the View & Buy link). The list is empty if nothing
        matches. In that case tell the customer honestly.
    """
    found = find_all(query, max_price, min_price, sort, near_price)[(max(int(page), 1) - 1) * MAX_RESULTS:]
    return found[:MAX_RESULTS]


def order_by(found: list, sort: str = "", near_price: float = 0) -> list:
    """The order the customer asked for. No request: the list stays as it is."""
    if near_price and near_price > 0:
        close = [p for p in found if abs(p["price"] - near_price) <= near_price * 0.3]
        return sorted(close or found, key=lambda p: abs(p["price"] - near_price))
    if sort in ("price_high", "price_low"):
        return sorted(found, key=lambda p: p["price"], reverse=sort == "price_high")
    return found


def find_all(query: str = "", max_price: float = 0, min_price: float = 0,
             sort: str = "", near_price: float = 0) -> list[dict]:
    """Every in-stock match, best first."""
    keywords = _split_keywords(query)
    age = _age(query)
    catalog = shopify_live.all_in_stock()
    kids = bool(KIDS_WORDS & set(keywords)) or 0 < age <= 14
    # Sarees, bags, watches and jewellery have their own matching rules.
    other = bool(re.search(r"sar(ee|i)|backpack|\bbag|watch|jewel", " ".join(keywords)))
    if other and kids:
        keywords = [w for w in keywords
                    if w not in KIDS_WORDS and w not in ("year", "old", str(age))]
        kids = False
    if kids and "boy" not in keywords:
        found = _search_kids(keywords, age, catalog)
        if "baby" in keywords:
            found = [p for p in found if "baby" in p["title"].lower()] or found
    else:
        found = [p for p in catalog if _matches(p, keywords)]
    found = [p for p in found
             if not (max_price and max_price > 0 and p["price"] > max_price)
             and not (min_price and p["price"] < min_price)]
    found = [p for p in found if p["price"] > 1]  # hide the Rs.1 stitching add-on
    found.sort(key=lambda p: p["price"], reverse=bool(max_price and max_price > 0))
    if kids:  # party wear first, and one per category before repeats
        found.sort(key=lambda p: not re.search(PARTY, p["title"], re.I))
        seen, rank = {}, {}
        for p in found:
            rank[p["id"]] = seen[p["category"]] = seen.get(p["category"], 0) + 1
        found.sort(key=lambda p: rank[p["id"]])
    found = order_by(found, sort, near_price)
    return [{k: p[k] for k in ("title", "price", "image_url", "product_url")}
            for p in found]


KEEP_WORDS = {"saree", "half"}
FABRICS = {"silk", "cotton", "tissue", "organza", "banarasi"}


def search_close(query: str = "", max_price: float = 0, min_price: float = 0,
                 sort: str = "", near_price: float = 0) -> list[dict]:
    """Nearest in-stock products when the exact search is empty. Sarees relax the
    occasion, then colour, then fabric. The budget is relaxed last. The product
    type is never changed."""
    words = _split_keywords(query)
    levels = [words]
    if "saree" in words and not KIDS_WORDS & set(words):
        levels += [[w for w in words if w in KEEP_WORDS | FABRICS | COLOURS],
                   *[[w for w in words if w in KEEP_WORDS | FABRICS or w == c]
                     for c in words if c in COLOURS],  # one asked colour
                   [w for w in words if w in KEEP_WORDS | FABRICS],
                   [w for w in words if w in KEEP_WORDS]]
    catalog = [p for p in shopify_live.all_in_stock() if p["price"] > 1]
    matches = [[p for p in catalog if _matches(p, level)] for level in levels]
    found = []
    for group in matches:  # inside the budget first
        found = [p for p in group
                 if not (max_price and p["price"] > max_price)
                 and not (min_price and p["price"] < min_price)]
        if found:
            found.sort(key=lambda p: p["price"], reverse=bool(max_price))
            break
    if not found:  # nothing in budget: nearest price
        target = max_price or min_price or 0
        found = sorted(next((g for g in matches if g), []),
                       key=lambda p: abs(p["price"] - target))
    return [{k: p[k] for k in ("title", "price", "image_url", "product_url")}
            for p in order_by(found, sort, near_price)[:MAX_RESULTS]]


def top_picks() -> list[dict]:
    """A few products from the main sections, shown with the collection links."""
    picks = []
    for query, budget, count in (("silk saree", 1500, 2), ("cotton saree", 0, 2),
                                 ("designer saree", 0, 1), ("half saree", 0, 1)):
        picks += search_products(query, budget)[:count]
    return picks


def product_details(name: str) -> list[dict]:
    """Get one particular product again, with its live price and stock.

    Use this when the customer means a product already shown ("that saree", "the
    pink one", "athu price"). Do not search again for that.

    Args:
        name: The exact full product title, copied from earlier in this chat.

    Returns:
        A list with that product. It is empty if that product is not in stock
        now: say so, and ask before showing similar ones.
    """
    def key(text):
        return re.sub(r"[\W_]+", "", text.lower())

    # Exact title only. A "closest title" match showed a different saree when
    # the asked one was sold out.
    for p in shopify_live.all_in_stock():
        if p["price"] > 1 and key(p["title"]) == key(name):
            return [{k: p[k] for k in ("title", "price", "image_url", "product_url")}]
    return []


# ----------------------------------------------------------------------------
# Offers and collections
# ----------------------------------------------------------------------------
MAX_OFFERS = 8


def get_offers(max_price: float = 0) -> list[dict]:
    """Get the current offers: in-stock products that are discounted on the website.

    Use this whenever the customer asks about offers, deals, discounts or sale.
    An empty list means there are no offers right now; say so honestly.

    Args:
        max_price: Budget in rupees, for "offers under 1500". 0 for no limit.

    Returns:
        A list of dictionaries with "title", "price" (offer price in ₹),
        "compare_at_price" (original price), "image_url" and "product_url".
    """
    deals = [p for p in shopify_live.all_in_stock()
             if p["price"] > 1 and p["compare_at_price"] > p["price"]
             and not (max_price and p["price"] > max_price)]
    deals.sort(key=lambda p: p["price"] / p["compare_at_price"])  # biggest discount first
    rank, seen = {}, {}
    for p in deals:  # best of each category first, so the list is mixed
        rank[p["id"]] = seen[p["category"]] = seen.get(p["category"], 0) + 1
    deals.sort(key=lambda p: rank[p["id"]])
    keys = ("title", "price", "compare_at_price", "image_url", "product_url")
    return [{k: p[k] for k in keys} for p in deals[:MAX_OFFERS]]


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
def _has(text: str, words: tuple) -> bool:
    """Match only at the start of a word: "live" must not match "delivery"."""
    return bool(re.search(rf"\b(?:{'|'.join(words)})", text))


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
            "video call", "contact", "whatsapp", "shop timing", "gold house",
            "job vacancy", "pre pleating", "zip and go", "one minute saree".

    Returns:
        Plain text with the verified answer. If the topic is not recognised,
        a short overview of the topics available is returned instead.
    """
    t = (topic or "").lower()

    # Services and special numbers come first, even if a city is also named.
    special = [text for words, text in (
        (("pre.?pleat", "pleating"), kb.PRE_PLEATING),
        (("zip", "one.?min"), kb.STITCHING),
        (("gold",), kb.GOLD_HOUSE),
        (("job", "vacanc", "career", r"velai\b"), kb.JOB_VACANCY),
        (("exchange", "return", "refund"), "Exchange: " + kb.returns_text()),
    ) if _has(t, words)]
    if special:
        return "\n\n".join(special)

    # A specific city -> return only that showroom.
    for showroom in kb.SHOWROOMS:
        if re.search(rf"\b{showroom['city'].lower()}\b", t):
            return kb.showroom_line(showroom)

    parts = []

    if _has(t, ("ship", "deliver", "courier", "worldwide", "international")):
        parts.append("Shipping: " + kb.shipping_text())
    if _has(t, ("cod", "cash")):
        parts.append("COD: " + kb.cod_text())
    if _has(t, ("timing", "open", "clos", "hour")):
        parts.append(kb.SHOP_HOURS)
    # A plain "policy" / "policies" question -> all policies together
    # (only when nothing more specific, like shipping or returns, matched).
    general_policy = not parts and "polic" in t
    if general_policy:
        parts.extend([
            "Shipping: " + kb.shipping_text(),
            "COD: " + kb.cod_text(),
            "Returns: " + kb.returns_text(),
        ])
    if _has(t, ("video", r"live\b", "virtual")):
        parts.append("Video Call Shopping: " + kb.video_call_text())
    if _has(t, ("contact", "email", "mail", "whatsapp", "phone", "call", "number", "support")):
        parts.append("Contact: " + kb.contact_text())
    if not general_policy and _has(t, ("showroom", "branch", "store", r"shops?\b", "address", "location", "visit", "kadai", "where")):
        parts.append(kb.all_showrooms_text())
    if _has(t, ("brand", "history", "about", "founder", "founded", "story", "heritage", "tharathin", "since", "year")):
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

    Call this only when the customer asks for a person or video call, has a bulk
    or custom order, or has an order, delivery or payment problem. Do NOT call it
    for bridal, budget or product questions: show products for those. Share the call number, the
    WhatsApp number and the Video Call Shopping option in your reply.

    Returns:
        A dictionary with:
        "call" (str): support phone number for calls.
        "whatsapp" (str): WhatsApp number.
        "email" (str): Support email address.
        "video_call_shopping" (dict): "name", "description" and "how_to_book".
        "recommended_for" (list[str]): Situations where this should be offered.
        "high_value_threshold" (int): Budget in ₹ above which it is recommended.
    """
    return {
        "call": kb.CONTACT["phone"],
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
ZIP_AND_GO_RATES = {"our_saree": 300, "other_saree": 1200}  # our_saree: website price
ONE_MINUTE_RATE = 200  # website price
INSKIRT_RATES = {
    "95": ("Cotton Inskirt 7 Part (95 cm)", 270),
    "100": ("Cotton Inskirt 7 Part (100 cm)", 290),
    "readymade": ("Ready-made Cotton Petticoat", 250),
}


def tailoring_card() -> list[dict]:
    """The product page's Tailoring Details popup, as groups for the chat card."""
    return [
        {"title": "Blouse Stitching", "note": "Choose any one", "rows": [
            {"name": "Zip & Go", "price": ZIP_AND_GO_RATES["our_saree"]},
            {"name": "One Minute", "price": ONE_MINUTE_RATE},
            {"name": "Blouse"}]},
        {"title": "Fall and Edges", "rows": [{"name": "Fall and Edge", "price": 150}]},
        {"title": "Inskirt - 7 Part", "rows": [
            {"name": "100 cm", "price": INSKIRT_RATES["100"][1]},
            {"name": "95 cm", "price": INSKIRT_RATES["95"][1]}]},
    ]


def calculate_tailoring_cost(blouse_type: str = "none", zip_and_go: bool = False,
                             one_minute_saree: bool = False, fall_and_edge: bool = False,
                             padded: bool = False, inskirt_size: str = "none",
                             other_saree: bool = False) -> dict:
    """Calculate the EXTRA tailoring charges (in Rupees) on top of the saree price.

    Use this for any question about blouse stitching, padding, Zip & Go,
    One Minute (ready-to-wear) saree, fall and edge, or inskirt cost. Never
    calculate these charges yourself.

    Args:
        blouse_type: "none", "regular" or "princess" (princess cut).
        zip_and_go: True for Zip & Go stitching.
        one_minute_saree: True for One Minute ready-to-wear saree stitching. Give a
            blouse_type too if the blouse is also to be stitched.
        other_saree: True if the saree was NOT bought from our shop (Zip & Go rate).
        fall_and_edge: True for fall and edge stitching.
        padded: True for a padded blouse (needs a blouse_type).
        inskirt_size: "none", "95", "100" (cotton 7 part, cm) or "readymade".

    Returns:
        "items" (list of {"name", "price"}), "total_extra_cost" (int, Rupees)
        and "notes" (list of str: choices that were NOT charged, and why).
    """
    if zip_and_go and one_minute_saree:
        # Two different ways to ready-pleat one saree, so never one total.
        rest = (fall_and_edge, padded, inskirt_size, other_saree)
        return {
            "options": [calculate_tailoring_cost(blouse_type, True, False, *rest),
                        calculate_tailoring_cost(blouse_type, False, True, *rest)],
            "notes": ["Zip & Go and One Minute Saree are two separate services. "
                      "Give each price on its own, do not add them, and ask which one they want."],
        }

    items, notes = [], []

    def add(name, price):
        items.append({"name": name, "price": price})

    blouse = (blouse_type or "none").lower().strip()
    has_blouse = False
    service = zip_and_go or one_minute_saree
    for key, price in BLOUSE_RATES.items():
        if key in blouse and service:
            has_blouse = True
            break
        if key in blouse:
            add(f"{key.title()} Cut Blouse Stitching" if key == "princess"
                else "Regular Blouse Stitching", price)
            has_blouse = True
            break
    if not has_blouse and blouse not in ("", "none"):
        notes.append(f"Unknown blouse type '{blouse_type}'. Choose regular or princess.")

    if service and (has_blouse or padded):
        notes.append("The website offers Zip & Go, One Minute or Blouse as one choice. The price for "
                     "both together is not confirmed: say blouse stitching is not included in this "
                     "amount and our team can confirm it.")

    if padded and not service:
        if has_blouse:
            add("Padded Option", 400)
        else:
            notes.append("Padded Option (+Rs.400) needs a blouse type: regular or princess.")

    if zip_and_go:
        add("Zip & Go Stitching",
            ZIP_AND_GO_RATES["other_saree" if other_saree else "our_saree"])
    if one_minute_saree:
        add("One Minute Saree", ONE_MINUTE_RATE)
    if service:
        notes.append("Ready in 2 to 3 days from the shop, 5 to 7 days for online / courier orders.")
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

    saved = store.save_lead(name, digits, interest)

    message = (f"Vanakkam! I am {name} ({digits}). "
               f"I would like to book Video Call Shopping for: {interest}")
    return {
        "success": True,
        "confirmation": (f"Thank you {name}, your video call request is saved." if saved
                         else f"Thank you {name}, please send the WhatsApp message to confirm."),
        "whatsapp_url": f"https://wa.me/916384111286?text={quote(message)}",
    }


# ----------------------------------------------------------------------------
# Tool 6: show_order_form
# ----------------------------------------------------------------------------
ORDER_PURPOSES = ("track", "details", "return", "exchange")


def show_order_form(purpose: str) -> dict:
    """Show the secure order form in the chat, for the customer's OWN existing order.

    Call this when the customer wants an order status, update, tracking or
    delivery news ("track"), wants to see what they ordered, when, or the price
    ("details"), or wants to return ("return") or exchange ("exchange") a
    product they already bought online. Do NOT call it for a general question
    about the return or exchange policy, or about how to place a new order.

    Args:
        purpose: "track", "details", "return" or "exchange".

    Returns:
        A note about the form that is now shown below your reply.
    """
    purpose = (purpose or "").lower().strip()
    if purpose not in ORDER_PURPOSES:
        purpose = "track"
    return {
        "purpose": purpose,
        "note": ("The form is shown below your reply. It asks for the order number and "
                 "the last 4 digits of the order phone number"
                 + (", and an optional reason" if purpose in ("return", "exchange") else "")
                 + ". The app shows the result and next steps itself; you cannot see them."),
    }


# ----------------------------------------------------------------------------
# Tool 7: showroom_exchange
# ----------------------------------------------------------------------------
def showroom_exchange(city: str = "") -> dict:
    """Help a customer exchange or return something they bought at a SHOWROOM.

    Call with an empty city if the customer has not said which branch they
    bought from: branch buttons are shown. Call again with the city once they
    choose it: that branch's card is shown.

    Args:
        city: "Eral", "Tiruchendur", "Thoothukudi", "Chennai", "Tirunelveli",
            "Dindigul", or empty if not known yet.

    Returns:
        "city" (str, empty if still needed) and what to tell the customer.
    """
    for showroom in kb.SHOWROOMS:
        if showroom["city"].lower() in (city or "").lower():
            return {"city": showroom["city"], "branch": kb.showroom_line(showroom),
                    "note": ("Give this branch's phone number and kindly ask them to check with "
                             "the branch in person or by call. Do not list exchange conditions.")}
    return {"city": "", "note": "Ask which branch they bought from. Branch buttons are shown."}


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