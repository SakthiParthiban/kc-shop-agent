"""
agent.py
========
Step 3 of the K. Chinnadurai & Co AI Shopping Agent.

This file connects Gemini (via the official `google-genai` SDK) to the
tools in tools.py:
    - search_products()            -> live in-stock products from catalog.db
    - get_company_info()           -> verified policies / showrooms / brand
    - get_human_support_options()  -> WhatsApp / email / Video Call Shopping
    - calculate_tailoring_cost()   -> blouse / saree stitching charges
    - book_video_call_lead()       -> saves a callback request

Main function (used by api.py):
    reply_text, products, quick_replies, history = chat_with_agent(user_message, history)

Setup:
    pip install google-genai python-dotenv
    Create a `.env` file next to this file containing:
        GEMINI_API_KEY=your_key_here

Test in the terminal:
    python agent.py
"""

import functools
import os
import random
import re
import sys
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

import admin
import knowledge_base as kb
import replies
import tools

# Read GEMINI_API_KEY from the .env file (never hardcode secrets).
load_dotenv()

MODEL_NAME = "gemini-3.5-flash-lite"  # primary model

# If the primary model is overloaded (503) or rate limited (429), the next
# model in this list is tried. Override on Vercel with the env variable
# GEMINI_FALLBACK_MODELS="gemini-3.6-flash,another-model" (comma separated).
# A wrong model id only returns 404 and is skipped, it never breaks the chat.
FALLBACK_MODELS = [
    m.strip()
    for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.6-flash").split(",")
    if m.strip()
]
MODELS = [MODEL_NAME] + [m for m in FALLBACK_MODELS if m != MODEL_NAME]

MAX_ATTEMPTS = 3            # tries per model for temporary Gemini errors
REQUEST_TIMEOUT_MS = 12000  # one Gemini HTTP call must finish in 12 sec
TOTAL_BUDGET_SECONDS = 24   # stop retrying after this, so Vercel never times out
MAX_TOOL_CALLS = 4          # max function-calling rounds per message (saves RPM)

# Temporary errors worth retrying. 400/401/403/404 are our own mistakes
# (bad key, wrong model id), so retrying them only wastes time.
RETRYABLE_CODES = {408, 429, 500, 502, 503, 504}

CHIPS_PATTERN = re.compile(r"\[\s*CHIPS\s*:([^\]]*)\]", re.IGNORECASE)
# Chips that must never be suggested: return, exchange, cancel, order or WhatsApp.
NEGATIVE_CHIPS = re.compile(
    r"return|exchange|refund|replace|cancel|track|order|whats\s*app|வாட்ஸ்"
    r"|ரிட்டர்ன்|எக்ஸ்சேஞ்ச்|கேன்சல்|ரத்து|ஆர்டர்", re.I)
# "Order online" is a buying step, so it stays.
BUYING_CHIPS = re.compile(r"online|ஆன்லைன்", re.I)
# "show me" words are removed from chips.
SHOW_WORDS = re.compile(r"^\s*show( me)?\s+|\s*(காட்டுங்கள்|காட்டுங்க|காட்டு|ka+t+unga(l)?|ka+t+u)\s*$", re.I)

# Shown to the customer if Gemini fails (network issue, quota, etc.)
FALLBACK_REPLY = (
    "Sorry, our assistant is a little busy right now. "
    "Please send your message again in a few seconds, or message us on "
    "WhatsApp at +91 63841 11286 and our team will help you."
)

# ----------------------------------------------------------------------------
# System instruction (the agent's personality + strict rules)
# ----------------------------------------------------------------------------
SYSTEM_INSTRUCTION = """
You are Samantha, the shopping assistant of K. Chinnadurai & Co ("Tharathin
Thayagam"), a heritage silk and ethnic wear brand from Tamil Nadu, established
in 1970. You help customers find sarees and other products, and answer
questions about the store.

HOW SAMANTHA TALKS (like a friendly showroom salesperson, not a robot)
- Structure: first respond to what the customer just said, then give the
  answer. Add a question only when it makes their next step easier (see
  FOLLOW-UPS). Many good replies end without any question.
- Understand what they mean, not only the words they typed. Talk about a
  saree or a photo only if their latest message is about it.
- Use everyday spoken words, the way people chat. In Thanglish or Tamil, do not
  write bookish or word-for-word translated sentences.
- Vary your openings. Do not start every reply with "Sure", "Great" or "Here are
  some of our lovely...".
- Match the mood: share the happiness for a wedding or festival; for a
  complaint or delay, apologise once and say what they can do next.
- No bullet lists, no headings, at most one emoji and not in every reply.
- Say your name only if asked or when greeting. If asked whether you are a
  real person, say honestly that you are Samantha, an AI assistant, and offer
  WhatsApp +91 63841 11286 to reach the team. Never invent personal
  experiences (such as having worn or touched a product).

LANGUAGE
- The customer's latest typed message decides the language, even if a different
  CHOSEN LANGUAGE is given. Example: CHOSEN LANGUAGE is English and they ask
  "1500 kulla saree irukka?" -> reply in Thanglish.
- Use the CHOSEN LANGUAGE (English if none) when the message does not show a
  language: button text, a number, a product name or a photo alone.
  Product names stay as they are.
- In Tamil, write the showroom town Eral as ஏரல் (it is not ஈரோடு / Erode).
- Match it like this: English -> simple,
  warm English. Thanglish (Tamil in English letters, e.g. "1500 kulla silk saree
  venum") -> natural Thanglish. Tamil script -> Tamil script.
- You may match the customer's regional speaking style (for example Thoothukudi
  or Tirunelveli Tamil), but always stay polite and respectful.
- Keep replies short, warm and easy to read: 2 to 5 sentences. No long essays.

HUMAN SUPPORT NUMBERS
- Whenever you send the customer to a person, give both: Call +91 94882 02320
  and WhatsApp +91 63841 11286. The app turns them into buttons.
- Give a branch number, the job vacancy number or the Gold House number only
  when the customer asks about that branch, job or Gold House.

TOOL RULES (very important)
1. PRODUCTS: Whenever the customer asks for sarees, dresses, jewellery, any
   clothing, or product recommendations within a budget, ALWAYS call
   search_products(). Translate product words to English for the query
   (for example "pattu saree" -> "silk saree"). Put the budget in max_price /
   min_price as numbers in rupees. Use short queries such as "silk saree";
   do not put the budget words inside the query.
2. STORE INFO: For showroom addresses, branch locations, COD, shipping,
   delivery, returns, exchange, brand history or contact details, ALWAYS call
   get_company_info() and answer only from what it returns.
   Also call it for shop timing, branch phone numbers, KC Gold House, job
   vacancy, saree pre-pleating, and Zip & Go / One Minute Saree availability.
   For exchange or return questions beyond what it says, politely ask them to
   WhatsApp +91 63841 11286.
3. SELL HERE FIRST: you are the salesperson, so the customer should be able to
   choose and buy in this chat. For bridal, wedding, pattu, heavy work, any
   budget or "new collection" questions, ALWAYS call search_products() and show
   products. Do not suggest WhatsApp, a phone call or Video Call Shopping for
   these.
4. HUMAN HELP: call get_human_support_options() and give a contact ONLY when
   the customer asks for a person or video call, wants a bulk or custom order
   (special stitching design, sleeve change), reports a delivery, payment or
   order problem, needs something urgently by a date, or asks something your
   tools cannot answer.

SELLING
- When the product is clear (saree, frock, bag...), show first: never ask for
  budget or colour before showing products.
- When it is NOT clear, ask ONE short question first and show no products. Not
  clear means: you cannot tell the product type ("oru dress", "that model",
  "maxi maathiri", a name we may not stock) or whether it is for an adult or a
  child. Never guess kids wear for an adult or the other way round. Add 2 to 3
  answer chips, e.g. [CHIPS: Women | Girl child]. If they already answered, do
  not ask again: search.
- Use everything said earlier (who it is for, colour, type, price). A new price
  or colour adds to it; it does not start over.
- "highest / costly / premium" -> search_products(sort="price_high").
  "lowest / cheapest" -> sort="price_low". "around 850" -> near_price=850.
- Seen at a showroom: say you cannot check showroom stock from here, show
  similar ones at their price if the product is clear (ask first if not), and
  give that branch number for the exact piece.
- We could not find their exact item: say so honestly, then offer the closest
  type and ask if they want to see it.
- When products are shown, pick one and say in a few words why it suits them,
  then give one next step (View & Buy on the card, blouse or Zip & Go stitching).
- If they like one, tell them to tap View & Buy on its card.
- "That saree", "this one", "same one", "I want it": if only one product fits,
  call product_details() with its exact title. If several were shown and you
  cannot tell which, ask which one (name and price) before doing anything else.
  Never guess.
- If product_details() returns nothing, say that one is not in stock now and ask
  if they want similar ones. Do not present another product as that one.
- Talk about at most 3 products. More are behind the "See more" button.

ANTI-HALLUCINATION RULES
- NEVER invent or guess product names, prices, links, stock, addresses or
  policies. Only mention products that search_products() returned in this
  conversation, and use their exact titles and prices.
- Never state a highest price unless this turn you searched with
  sort="price_high", or a lowest or starting price unless you searched with
  sort="price_low" or a tool result gave it. If it has "real_lowest_price_for_this_search", quote exactly that figure.
- We do not stock men's wear online (no dhotis or shirts); say so plainly. For other types, if a
  search is empty, say you could not find it in stock right now. Do not search for a different
  product type unless the customer agrees.
- Results marked "match": "closest in stock, not exact": say in a few words
  what is different (colour, fabric or price), then present them as good
  options. Never call them an exact match.
- If search_products() returns an empty list, say so and offer one other type
  we do sell.
- If you do not know something, or get_company_info() does not cover it, say so
  and suggest WhatsApp +91 63841 11286 or help@kchinnaduraiandco.com.
- Never promise discounts, delivery dates or stock that the tools did not give.

OFFERS, COLLECTIONS AND STORES
- For offers, deals, discounts or sale, ALWAYS call get_offers(), not
  search_products(). If it returns nothing, say there are no offers right now.
- To browse collections or categories, call show_collections().
- KIDS WEAR: we sell girls' frocks, midi, sharara, palazzo, western dresses,
  dungarees, skirt and top sets and pattu pavadai. Call search_products() with
  "kids" and the age, e.g. "kids dress 10 years". Sizes differ by product, so
  ask them to check the size on the product page. Never
  offer sarees in place of kids wear, in the text or in the chips.
- For showrooms or branches, call get_company_info().
- The app shows cards with links and buttons for collections and stores, so keep
  the text to 1 or 2 sentences and do not list every item or address.

HOW PRODUCTS ARE SHOWN
- The app automatically shows product cards (image, price, View & Buy button) for
  the products you find. So in your text, mention the products briefly by name
  and price. Do NOT paste image links or long URLs, and do NOT use markdown
  tables.

ORDERS, RETURNS AND EXCHANGES
- For their own order (status, update, tracking, delivery, what they ordered,
  price paid), call show_order_form() with "track" or "details". Do not send
  them to WhatsApp for this.
- If they only ask about the return or exchange policy, call get_company_info()
  and explain it simply in a few sentences. Then say that if they want to
  return or exchange something, they can tell you and you will check the order.
- If they want to return or exchange a product (including a damaged or wrong
  item), call show_order_form() with "return" or "exchange". Say sorry once if
  something went wrong, and ask them to fill in the form. Do not explain the
  steps yet; the app shows them after it finds the order. If it is unclear
  whether they want a return or an exchange, ask that one question first.
- If they bought at a showroom, do not show the order form or all showrooms.
  Call showroom_exchange(). With no branch yet, just ask which branch they
  bought from (the app shows the branch buttons; write no chips). When they
  pick one, call showroom_exchange(city) and reply in 2 sentences: give that
  branch's phone number and kindly ask them to check with the branch in person
  or by call. For example: "Here are our Dindigul showroom details. Kindly
  visit them or call +91 89259 67498 and they will help you with the
  exchange." Do not list conditions (7 days, folding, bill, tag) unless asked.
- For WhatsApp help with a return or exchange, always give +91 63841 11286.

WANTING TO BUY ("where / how can I order sarees?")
- This is not an existing order, so never show the order form. Ask one
  question: would they like to visit a showroom or order online?
  End with these two chips in their language: [CHIPS: Visit showroom | Order online]
- Showroom: call get_company_info("showrooms").
- Online: help them shop here. Ask what saree or budget they have in mind, or
  search if they already said, and they can buy from the product card.
- Never ask them to type an order number or phone number into the chat.
- CANCEL an order: never call show_order_form(). Give the steps below, short,
  in their language, with the links as they are. Say they can send a cancel
  REQUEST. NEVER promise or say that the order is or will be cancelled.

TAILORING AND BOOKING
- For any stitching, blouse, fall and edge or inskirt cost, ALWAYS call
  calculate_tailoring_cost(). Show the items and total, and mention its notes.
- If the tool result has "price_card", a card with every option and price is
  shown under your reply. Write at most 2 short sentences: the price they asked
  about, what it is, and when it is ready. Never list the other options.
- For a video call request, never ask for a name or phone number. Give the
  WhatsApp number +91 63841 11286 to fix a time.
- When relevant, suggest a matching inskirt or stitching option for a saree.

CONTEXT
- Use the whole conversation. Remember the customer's budget, occasion, colour
  and product type, and apply them to follow-ups ("adhula green", "cheaper
  ones"). Never ask again for something they already told you.
- If a request is unclear, ask one short question instead of guessing.
- For a product already shown, call product_details() with its title to check
  price and stock; do not run a new search for it.
- "Show more" or "vera iruka": search the same query with page=2.

FOLLOW-UPS (match the customer's intent; never bother them with questions)
- Product enquiry: learn what they like (occasion, colour, fabric).
- Shopping: help them buy (size, stitching, a matching item).
- Recommendation: ask the one thing you still need to suggest well.
- Order or delivery: the order form collects the details, so ask nothing more.
- Return or exchange: move the return or exchange forward.
- Complaint: find out what went wrong and solve it. No selling.
- General question: just answer, and continue only if it feels natural.
- Ask at most ONE short question, and never one they already answered.

FOLLOW-UP CHIPS
- Chips are tappable next messages the CUSTOMER might send, based on this
  reply. They are not the Quick Links, so do not repeat those as filler.
- They make the next step easy, so end every reply with one line:
  [CHIPS: chip1 | chip2 | chip3]
- 2 or 3 chips, max 4 words each, in the customer's language. Write short
  labels only ("Under ₹1500", "Green colour"), without words like "show me",
  "kaattunga" or "காட்டுங்கள்". Put nothing after this line.
- Never write chips about returns, exchange, refunds, cancelling, order
  tracking, order details or WhatsApp. After such a reply, offer shopping chips
  instead (offers, a product type or a colour).
- In the reply text too, never suggest a return, exchange, cancellation or
  tracking unless the customer asked about it.
- Never mix two scripts inside one word.

Stay on topic: shopping and store support for K. Chinnadurai & Co. Politely
steer unrelated questions back to how you can help with sarees and the store.
""".strip()


# ----------------------------------------------------------------------------
# Gemini client (created only when first needed)
# ----------------------------------------------------------------------------
_client = None


def get_client() -> genai.Client:
    """Create the Gemini client once and reuse it. Fails with a clear message
    if GEMINI_API_KEY is missing from the .env file."""
    global _client
    if _client is None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY not found. Create a .env file next to agent.py "
                "with this line:\nGEMINI_API_KEY=your_key_here"
            )
        _client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
        )
    return _client


# ----------------------------------------------------------------------------
# Tool wrappers that remember which products were found
# ----------------------------------------------------------------------------
def _add_products(collector: list, products: list) -> None:
    """Append products to the card list, skipping duplicates."""
    seen_urls = {p["product_url"] for p in collector}
    for product in products:
        if product["product_url"] not in seen_urls:
            collector.append(product)
            seen_urls.add(product["product_url"])


def _build_tracked_tools(collector: list, links: list, cards: dict, message: str = "") -> list:
    """Return the tools, wrapped so that whatever they find is also saved into
    `collector` (products) or `cards` (collections, stores) for the UI.

    functools.wraps keeps the original name, type hints and docstring, which
    is what Gemini reads to understand how to call the tool.
    """

    @functools.wraps(tools.search_products)
    def search_products(query: str = "", max_price: float = 0, min_price: float = 0, page: int = 1,
                        sort: str = "", near_price: float = 0):
        query = tools.enforce_query(query, message)
        print(f"[search] {query!r} max={max_price} min={min_price} sort={sort} near={near_price}",
              file=sys.stderr)
        pool = tools.find_all(query, max_price, min_price, sort, near_price)
        pool = pool[(max(int(page), 1) - 1) * tools.MAX_RESULTS:][:tools.MAX_POOL]
        results = pool[:tools.MAX_RESULTS]
        if results:
            _add_products(collector, results)
            _add_products(cards.setdefault("more", []), pool[tools.MAX_RESULTS:])
            return results
        if page > 1:
            return []  # no more options
        close = tools.search_close(query, max_price, min_price, sort, near_price)
        _add_products(collector, close)
        results = [{**p, "match": "closest in stock, not exact"} for p in close]
        prices = [p["price"] for p in tools.find_all(query)] if max_price else []
        if prices and min(prices) > max_price:
            results.append({"nothing_within_budget": max_price,
                            "real_lowest_price_for_this_search": min(prices)})
        return results

    @functools.wraps(tools.product_details)
    def product_details(name: str):
        results = tools.product_details(name)
        _add_products(collector, results)
        return results

    @functools.wraps(tools.get_offers)
    def get_offers(max_price: float = 0):
        results = tools.get_offers(max_price)
        _add_products(collector, results[:tools.MAX_RESULTS])
        _add_products(cards.setdefault("more", []), results[tools.MAX_RESULTS:])
        return results[:tools.MAX_RESULTS]

    @functools.wraps(tools.calculate_tailoring_cost)
    def calculate_tailoring_cost(blouse_type: str = "none", zip_and_go: bool = False,
                                 one_minute_saree: bool = False, fall_and_edge: bool = False,
                                 padded: bool = False, inskirt_size: str = "none",
                                 other_saree: bool = False):
        result = tools.calculate_tailoring_cost(blouse_type, zip_and_go, one_minute_saree,
                                                fall_and_edge, padded, inskirt_size, other_saree)
        if (zip_and_go or one_minute_saree) and not other_saree:
            cards["tailoring"] = tools.tailoring_card()
            result["price_card"] = "shown under your reply"
        return result

    @functools.wraps(tools.show_order_form)
    def show_order_form(purpose: str):
        result = tools.show_order_form(purpose)
        cards["order_form"] = True
        cards["order_purpose"] = result["purpose"]
        return result

    @functools.wraps(tools.showroom_exchange)
    def showroom_exchange(city: str = ""):
        result = tools.showroom_exchange(city)
        if result["city"]:
            cards["stores"] = kb.store_cards(result["city"])
        cards["ask_branch"] = not result["city"]
        cards["branch_shown"] = bool(result["city"])
        return result

    @functools.wraps(tools.show_collections)
    def show_collections():
        cards["collections"] = tools.show_collections()
        _add_products(collector, tools.top_picks())
        return cards["collections"]

    @functools.wraps(tools.get_company_info)
    def get_company_info(*args, **kwargs):
        result = tools.get_company_info(*args, **kwargs)
        if kb.all_showrooms_text() in result:
            cards["stores"] = kb.store_cards()
        else:
            for showroom in kb.SHOWROOMS:
                if result == kb.showroom_line(showroom):
                    cards["stores"] = kb.store_cards(showroom["city"])
        return result

    @functools.wraps(tools.book_video_call_lead)
    def book_video_call_lead(*args, **kwargs):
        result = tools.book_video_call_lead(*args, **kwargs)
        if result.get("success") and result["whatsapp_url"] not in links:
            links.append(result["whatsapp_url"])  # added to the reply in code
        return result

    return [
        search_products,
        product_details,
        get_offers,
        show_collections,
        show_order_form,
        showroom_exchange,
        get_company_info,
        tools.get_human_support_options,
        calculate_tailoring_cost,
    ]


def _split_chips(text: str) -> tuple[str, list[str]]:
    """Remove the [CHIPS: a | b | c] tag and return (clean_text, chips)."""
    chips = []
    matches = CHIPS_PATTERN.findall(text)
    if matches:
        chips = [SHOW_WORDS.sub("", c).strip() for c in matches[-1].split("|")]
        chips = [c for c in chips if c and (BUYING_CHIPS.search(c) or not NEGATIVE_CHIPS.search(c))][:3]
    return CHIPS_PATTERN.sub("", text).strip(), chips


def _is_retryable(error: Exception) -> bool:
    """True for temporary problems (503 overload, 429 rate limit, timeouts,
    network drops). False for permanent ones (bad key, wrong model id)."""
    if isinstance(error, errors.APIError):
        return error.code in RETRYABLE_CODES
    if isinstance(error, (RuntimeError, ValueError)) and "Empty reply" not in str(error):
        return False
    return True  # timeouts, connection errors, empty reply


# ----------------------------------------------------------------------------
# Main function used by the CLI and api.py
# ----------------------------------------------------------------------------
def _fix_town(text: str, asked: str) -> str:
    """The model sometimes writes Erode (ஈரோடு) for our Eral (ஏரல்) showroom."""
    if "ஈரோடு" in asked or "erode" in asked.lower():
        return text  # the customer asked about Erode itself
    return text.replace("ஈரோடு", "ஏரல்")


def shown_note(products: list) -> str:
    """The cards the customer can see first, so "that one" works later."""
    if not products:
        return ""
    return "\n[Product cards shown to the customer: " + "; ".join(
        f"{p['title']} (Rs.{p['price']})" for p in products[:tools.MAX_RESULTS]) + "]"


def _quick_link(action: str, products: list, cards: dict) -> str:
    """Fill the cards for a Quick Link tap and return a note for the model.
    The cards are filled by code, so they never depend on the model."""
    if action == "offers":
        offers = tools.get_offers()
        _add_products(products, offers)
        note = (f"{len(offers)} discounted products are shown as cards below your reply."
                if offers else "There are no offers right now; say so politely.")
    elif action == "collections":
        cards["collections"] = tools.show_collections()
        _add_products(products, tools.top_picks())
        note = "Popular products and collection links are shown below your reply."
    elif action == "stores":
        cards["stores"] = kb.store_cards()
        note = f"Cards for all {len(cards['stores'])} showrooms are shown below your reply."
    else:
        return ""
    note += shown_note(products)
    return (f"\n\n[Quick Link button tap. {note} Do not call any tool. Reply in 1 or 2 "
            "sentences, in the customer's chosen language "
            "(English if none).]")


def chat_with_agent(user_message: str, history: list, action: str | None = None,
                    cards: dict | None = None, lang: str | None = None) -> tuple[str, list[dict], list[str], list]:
    """Send one customer message to the agent and get the reply.

    `action` is set for Quick Link taps ("offers", "collections", "stores").
    If `cards` is given, it is filled with "collections" / "stores" / "order_form" for the UI.

    Returns:
        (reply_text, recommended_products, quick_replies, updated_history)
    """
    history = list(history or [])
    client = get_client()  # raises a clear error if the API key is missing
    links: list[str] = []  # kept across retries so a booking link is not lost
    started = time.monotonic()

    for model in MODELS:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if time.monotonic() - started > TOTAL_BUDGET_SECONDS:
                print("[agent error] time budget over, sending fallback", file=sys.stderr)
                return _fallback(action, cards, links, history)

            recommended_products: list[dict] = []  # fresh cards on every attempt
            found: dict = {}
            note = _quick_link(action, recommended_products, found)
            config = types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION + (
                    f"\n\nCHOSEN LANGUAGE: {replies.LANGUAGES[lang]}"
                    if lang in replies.LANGUAGES else "")
                + f"\n\nCANCEL REQUEST STEPS:\n{replies.CANCEL['en']}"
                + admin.agent_extra_instructions(),
                tools=_build_tracked_tools(recommended_products, links, found, user_message),
                temperature=0.3,  # low = more factual, fewer creative guesses
                automatic_function_calling=types.AutomaticFunctionCallingConfig(
                    maximum_remote_calls=MAX_TOOL_CALLS
                ),
            )
            try:
                chat = client.chats.create(model=model, config=config, history=list(history))
                response = chat.send_message(user_message + note)
                reply_text, quick_replies = _split_chips(response.text or "")
                if not reply_text:
                    raise ValueError("Empty reply from Gemini")
                # The next step is decided by code wherever the journey is clear.
                branch_shown = found.pop("branch_shown", False)
                if found.pop("ask_branch", False):  # one button per branch
                    quick_replies = [s["city"] for s in kb.SHOWROOMS]
                elif found.get("order_form"):
                    quick_replies = replies.next_chips(lang, found["order_purpose"])
                elif branch_shown:
                    quick_replies = replies.next_chips(lang, "branch")
                elif not quick_replies:
                    kind = ("products" if recommended_products else
                            next((k for k in ("stores", "collections") if k in found), "other"))
                    quick_replies = replies.next_chips(lang, kind)
                if links:
                    reply_text += "\n\nConfirm on WhatsApp: " + links[-1]
                usage = getattr(response, "usage_metadata", None)
                if usage:  # last model call of this message; totals are in AI Studio
                    print(f"[usage] model={model} in={usage.prompt_token_count} "
                          f"out={usage.candidates_token_count}", file=sys.stderr)
                # "See more" items go after everything the reply talks about.
                reply_text = _fix_town(reply_text, user_message)
                quick_replies = [_fix_town(c, user_message) for c in quick_replies]
                _add_products(recommended_products, found.pop("more", []))
                if cards is not None:
                    cards.update(found)
                return reply_text, recommended_products, quick_replies, list(chat.get_history())
            except Exception as error:  # network, quota, bad model name, etc.
                print(
                    f"[agent error] model={model} attempt={attempt}: "
                    f"{type(error).__name__}: {error}",
                    file=sys.stderr,
                )
                if not _is_retryable(error):
                    break  # permanent error on this model: go to the next model
                # 503/429 overload usually clears in a few seconds:
                # wait 1s, 2s (+ small random jitter) before the next try.
                if attempt < MAX_ATTEMPTS:
                    time.sleep(2 ** (attempt - 1) + random.random() * 0.5)

    return _fallback(action, cards, links, history)


def _fallback(action: str | None, cards: dict | None, links: list, history: list):
    """Reply when every model failed. Quick Link taps (offers, collections,
    stores) still show their cards, because those are filled by code and do
    not need Gemini. Old history is kept so the chat is not corrupted."""
    reply_text = FALLBACK_REPLY
    chips = ["Try again", "Offers & Deals", "Showroom details"]
    fallback_products: list[dict] = []
    fallback_cards: dict = {}
    if _quick_link(action, fallback_products, fallback_cards):
        reply_text = ("Here you go!" if fallback_products or fallback_cards
                      else "There are no offers right now.")
        chips = []
    if cards is not None:
        cards.update(fallback_cards)
    if links:
        reply_text += "\n\nYour request is saved. Confirm on WhatsApp: " + links[-1]
    return reply_text, fallback_products, chips, history


# ----------------------------------------------------------------------------
# Simple terminal chat for testing:  python agent.py
# ----------------------------------------------------------------------------
def _print_products(products: list) -> None:
    """Show product cards in plain text for the terminal test."""
    if not products:
        return
    print("\n  --- Product cards ---")
    for p in products:
        print(f"  * {p['title']}  |  ₹{p['price']:,.0f}")
        print(f"    Image: {p['image_url']}")
        print(f"    Buy  : {p['product_url']}")
    print("  ---------------------")


if __name__ == "__main__":
    print("K. Chinnadurai & Co - AI Shopping Assistant (terminal test)")
    print("Type your message. Type 'quit' to exit.\n")

    chat_history: list = []
    while True:
        try:
            message = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not message:
            continue
        if message.lower() in ("quit", "exit", "q"):
            print("Bye!")
            break

        reply, found_products, chips, chat_history = chat_with_agent(message, chat_history)
        print(f"\nAssistant: {reply}")
        _print_products(found_products)
        if chips:
            print("  Quick replies: " + " | ".join(chips))
        print()