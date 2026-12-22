"""
knowledge_base.py
=================
Verified facts about K. Chinnadurai & Co, taken from CLAUDE.md.

IMPORTANT: Only put VERIFIED facts here. The AI agent reads these values
(through `get_company_info()` in tools.py) and repeats them to customers,
so a wrong address or policy here becomes a wrong answer in the chat.
"""

# ----------------------------------------------------------------------------
# Brand
# ----------------------------------------------------------------------------
BRAND = {
    "name": "K. Chinnadurai & Co",
    "tagline": "Tharathin Thayagam",
    "founded_year": 1970,
    "founder": "Mr. K. Chinnadurai",
    "website": "https://kchinnaduraiandco.com",
    "description": (
        "K. Chinnadurai & Co (\"Tharathin Thayagam\") is a heritage silk and "
        "ethnic wear brand from Tamil Nadu, founded in 1970 by "
        "Mr. K. Chinnadurai. The first showroom opened in Eral, and the brand "
        "now has 6 showrooms across Tamil Nadu."
    ),
}

# ----------------------------------------------------------------------------
# Shipping, COD and returns
# ----------------------------------------------------------------------------
POLICIES = {
    "shipping": {
        "free_shipping": "Free shipping across India on orders above ₹1,000.",
        "worldwide": "Worldwide shipping is available.",
        "time": "Standard shipping takes 5–7 business days.",
    },
    "cod": {
        "available": "Cash on Delivery (COD) is available for orders below ₹5,000.",
        "exclusion": "COD is not available for customizable orders.",
        "partial": "The website also shows: pay ₹199 now and the rest on delivery.",
    },
    "returns": {
        "window": "Easy returns and exchange are available up to 7 days.",
    },
}

# ----------------------------------------------------------------------------
# Contact and Video Call Shopping
# ----------------------------------------------------------------------------
CONTACT = {
    "email": "help@kchinnaduraiandco.com",
    "whatsapp": "+91 94882 02320",
}

VIDEO_CALL_SHOPPING = {
    "name": "Video Call Shopping",
    "description": (
        "K. Chinnadurai & Co offers live Video Call Shopping, where you can "
        "see sarees live and get personalized help choosing the right one."
    ),
    "how_to_book": f"Message us on WhatsApp at {CONTACT['whatsapp']}.",
}

# ----------------------------------------------------------------------------
# Showroom branches (6 locations)
# ----------------------------------------------------------------------------
SHOWROOMS = [
    {
        "city": "Eral",
        "opened": 1970,
        "address": "5/1, Sivan Kovil Keezha Theru, Opp. Eral Bus Stand, Eral – 628801",
    },
    {
        "city": "Tiruchendur",
        "opened": 2016,
        "address": "130, North Car Street, Tiruchendur – 628215",
    },
    {
        "city": "Thoothukudi",
        "opened": 2020,
        "address": "Toovipuram Main Road, Thoothukudi – 628001",
    },
    {
        "city": "Chennai",
        "opened": 2024,
        "address": "Velachery Main Road, Ramnagar, Palaniappa Nagar, Chennai – 600073",
    },
    {
        "city": "Tirunelveli",
        "opened": 2025,
        "address": "9, Thiruvananthapuram Road, Vannarpettai, Tirunelveli – 627003",
    },
    {
        "city": "Dindigul",
        "opened": 2026,
        "address": "Palani Rd, Opp. KT Super Speciality Hospital, Byepass Junction, Dindigul – 624002",
    },
]

# ----------------------------------------------------------------------------
# Store cards: photo, phone, directions and branch page (from /pages/our-stores)
# ----------------------------------------------------------------------------
SITE = "https://www.kchinnaduraiandco.com"
_FILES = f"{SITE}/cdn/shop/files"

# city -> (image file, phone, Google Maps link, branch page slug)
_STORE_EXTRAS = {
    "Eral": ("kc-erall.jpg?v=1774935490&width=600", "04630271254",
             "aY592Ps1HU7UwYjx8", "eral"),
    "Tiruchendur": ("DSC02226.jpg?v=1774936004&width=600", "04639242777",
                    "bcszthsdTKhTYw447", "thiruchendur"),
    "Thoothukudi": ("k-chinnadurai-and-co-toovipuram-thoothukudi-readymade-garment-retailers-3kFT9z2k40.avif?v=1774956490&width=600",
                    "04612111111", "tsepVHA9uqwAitgi8", "thoothukudi"),
    "Chennai": ("kc_chennai.jpg?v=1774934443&width=600", "04421111111",
                "woH55uJdaRm7Y87i6", "chennai"),
    "Tirunelveli": ("RKL_1940_JPG.jpg?v=1774956403&width=600", "04622111111",
                    "VAyBUErqziqbGkco8", "tirunelveli"),
    # Dindigul branch page link is not verified yet -> opens the Our Stores page.
    "Dindigul": ("kc_dindigul.jpg?v=1796635886&width=600", "04512222222",
                 "7ykGpExBaW4CKHCn8", None),
}


def store_cards(city: str = "") -> list:
    """Card data for every showroom, or only for one city."""
    cards = []
    for showroom in SHOWROOMS:
        name = showroom["city"]
        if city and name != city:
            continue
        image, phone, maps_id, slug = _STORE_EXTRAS[name]
        cards.append({
            "city": name,
            "opened": showroom["opened"],
            "address": showroom["address"],
            "image_url": f"{_FILES}/{image}",
            "phone": phone,
            "directions_url": f"https://maps.app.goo.gl/{maps_id}",
            "page_url": f"{SITE}/pages/stores/{slug}" if slug else f"{SITE}/pages/our-stores",
        })
    return cards


# ----------------------------------------------------------------------------
# Main navbar collections on the website
# ----------------------------------------------------------------------------
COLLECTIONS = [
    {"title": title, "url": f"{SITE}/collections/{handle}"}
    for title, handle in (
        ("Silk Sarees", "silk-sarees"),
        ("Cotton Sarees", "cotton-sarees"),
        ("Designer Sarees", "designer-sarees"),
        ("Half Sarees", "half-saree"),
        ("Pattu Pavadai", "pattu-pavadai-1"),
        ("Women's Collections", "chudi-material"),
        ("Christmas Collections", "christmas-collections"),
        ("Kids", "kids-wear"),
        ("Accessories", "jewellery-accessories"),
    )
]


# ----------------------------------------------------------------------------
# Rule used by the agent for high-value / bridal enquiries
# ----------------------------------------------------------------------------
HIGH_VALUE_THRESHOLD = 5000  # ₹. Above this, recommend Video Call / WhatsApp.


# ----------------------------------------------------------------------------
# Ready-made text blocks (used by get_company_info in tools.py)
# ----------------------------------------------------------------------------
def brand_text() -> str:
    """Brand history as plain text."""
    return BRAND["description"]


def shipping_text() -> str:
    """Shipping policy as plain text."""
    p = POLICIES["shipping"]
    return f"{p['free_shipping']} {p['worldwide']} {p['time']}"


def cod_text() -> str:
    """COD policy as plain text."""
    p = POLICIES["cod"]
    return f"{p['available']} {p['exclusion']} {p['partial']}"


def returns_text() -> str:
    """Return / exchange policy as plain text."""
    return POLICIES["returns"]["window"]


def video_call_text() -> str:
    """Video Call Shopping details as plain text."""
    v = VIDEO_CALL_SHOPPING
    return f"{v['description']} {v['how_to_book']}"


def contact_text() -> str:
    """Contact details as plain text."""
    return f"Email: {CONTACT['email']} | WhatsApp: {CONTACT['whatsapp']}"


def showroom_line(showroom: dict) -> str:
    """One showroom as a single readable line."""
    return f"{showroom['city']} (opened {showroom['opened']}): {showroom['address']}"


def all_showrooms_text() -> str:
    """All 6 showrooms as a numbered list."""
    lines = [f"{i}. {showroom_line(s)}" for i, s in enumerate(SHOWROOMS, start=1)]
    return f"We have {len(SHOWROOMS)} showrooms:\n" + "\n".join(lines)