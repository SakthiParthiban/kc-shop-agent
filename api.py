"""
api.py
======
FastAPI server for the K. Chinnadurai & Co React frontend.

Setup:
    pip install -r requirements.txt
Run:
    python -m uvicorn api:app --reload
"""

import logging
import os
import re

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from google.genai import types
from pydantic import BaseModel, Field

import admin
import orders
import replies
import store
import visual_search
from agent import shown_note, _quick_link, chat_with_agent

log = logging.getLogger("api")

app = FastAPI(title="K. Chinnadurai & Co AI Concierge")

app.include_router(admin.router)
app.add_middleware(admin.ChatLogger)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:9292",
        "http://localhost:9292",
        "https://www.kchinnaduraiandco.com",
        "https://kchinnaduraiandco.com",
        "https://qbrxpa-wb.myshopify.com",
    ],
    # draft/preview themes run on random subdomains like ym6yd5...shopifypreview.com
    allow_origin_regex=r"https://[a-z0-9-]+\.(shopifypreview|myshopify)\.com",
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_HISTORY_ITEMS = 20   # old messages are trimmed (fewer tokens, faster reply). A search
                         # turn is ~4 items (message, tool call, tool result, answer).

BUSY_REPLY = (
    "Sorry, our assistant is a little busy right now. Please send your message "
    "again in a few seconds, or message us on WhatsApp at +91 63841 11286."
)
BUSY_CHIPS = ["Try again", "Offers & Deals", "Showroom details"]


def busy_response(text: str = BUSY_REPLY) -> "ChatResponse":
    """A normal 200 reply, so the website shows a friendly message instead of
    the generic "could not connect" error."""
    return ChatResponse(reply=text, products=[], quick_replies=BUSY_CHIPS)


def _starts_a_turn(content) -> bool:
    """True if this history item is the customer's own text message (not a tool
    result). A trimmed history must start here, or Gemini rejects it."""
    parts = getattr(content, "parts", None) or []
    return (
        getattr(content, "role", None) == "user"
        and any(getattr(part, "text", None) for part in parts)
        and not any(getattr(part, "function_response", None) for part in parts)
    )


def shrink_old_results(history: list) -> None:
    """Drop long URLs from older search results: fewer tokens, same facts."""
    for content in history[:-6]:
        for part in content.parts or []:
            response = getattr(part.function_response, "response", None)
            if response and isinstance(response.get("result"), list):
                response["result"] = [
                    {k: v for k, v in item.items() if not k.endswith("url")}
                    if isinstance(item, dict) else item
                    for item in response["result"]]


def trim_history(history: list) -> list:
    """Keep only the latest messages, cutting at a safe turn boundary."""
    if len(history) <= MAX_HISTORY_ITEMS:
        return history
    trimmed = history[-MAX_HISTORY_ITEMS:]
    for i, content in enumerate(trimmed):
        if _starts_a_turn(content):
            return trimmed[i:]
    return []  # no safe start found: begin a fresh chat rather than break it


def _env_int(name: str, default: int) -> int:
    try:
        return max(0, int(os.getenv(name, default)))
    except ValueError:
        return default


# All customers together. Only AI work counts (typed AI chats and photo searches);
# button taps, offers and "track my order" never touch these. Set in .env / Vercel.
DAILY_CAP = _env_int("DAILY_CAP", 3000)    # AI messages per day (UTC day)
HOURLY_CAP = _env_int("HOURLY_CAP", 400)   # AI messages per hour; stops a bot burning the daily cap

# (per minute, per day). IP limits are looser: many mobile customers share one IP address.
LIMITS = {
    "chat":  {"session": (10, 60), "ip": (40, 300)},
    "photo": {"session": (3, 5),   "ip": (12, 50)},
}


def limited_response(kind: str, lang: str | None) -> "ChatResponse":
    """A normal 200 reply (never a 429) with a way to reach the team.
    kind: "user" = this customer sent too much, "busy" = the shared AI caps are used up."""
    texts = replies.LIMITED[kind]
    return ChatResponse(reply=texts.get(lang or "en", texts["en"]), products=[],
                        quick_replies=replies.LIMITED_CHIPS)


def client_ip(http: Request) -> str:
    forwarded = http.headers.get("x-real-ip") or http.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (http.client.host if http.client else "unknown")


def within_limits(http: Request, session_id: str, kind: str) -> bool:
    """Per customer limits (session and IP). Free for button taps too, but these
    never count toward the shared AI caps. See ai_capacity_left()."""
    ip = client_ip(http)
    (s_min, s_day), (i_min, i_day) = LIMITS[kind]["session"], LIMITS[kind]["ip"]
    return (store.allow(f"{kind}:s:{session_id}", s_min, 60)
            and store.allow(f"{kind}:s:{session_id}", s_day, 86400)
            and store.allow(f"{kind}:ip:{ip}", i_min, 60)
            and store.allow(f"{kind}:ip:{ip}", i_day, 86400))


def ai_capacity_left() -> bool:
    """Count one AI message against the hourly and daily caps. Call right before an
    AI call only. The hourly cap is checked first, so a blocked request never uses up
    the daily cap. A cap of 0 turns that cap off."""
    return ((not HOURLY_CAP or store.allow("ai", HOURLY_CAP, 3600))
            and (not DAILY_CAP or store.allow("ai", DAILY_CAP, 86400)))


# Typed messages and chips that only ask for offers. Handled like the Offers
# button, so the answer never depends on the AI remembering to call a tool.
OFFER_WORDS = re.compile(r"\boffers?\b|\bdeals?\b|\bdiscounts?\b|\bsale\b|சலுகை|ஆஃபர்", re.I)
# If the message also names a product or a budget, the AI should handle it.
DETAIL_WORDS = re.compile(r"saree|silk|cotton|kids?|girl|frock|dress|pavadai|lehenga|watch|bag|jewel|\d|சேலை", re.I)


# Words that show a message is Thanglish. Whole words only, so English never matches.
THANGLISH_WORDS = re.compile(
    r"\b(enna|ennoda|enoda|epdi|eppadi|eppo|enga|venum|vendum|venuma|irukk?a|irukku|irukkum|pannanum|pannunga|"
    r"pannalam|kaatt?unga|kaatt?u|sollunga|theriyanum|pathi|kulla|varum|evlo|evvalavu|illa|vanakkam|"
    r"anuppunga|podunga|vaanganum|seekiram)\b", re.I)


def typed_language(message: str, chosen: str | None) -> str | None:
    """What the customer actually typed wins over the language picked at the start."""
    if re.search(r"[\u0B80-\u0BFF]", message):
        return "ta"
    if THANGLISH_WORDS.search(message):
        return "tanglish"
    return chosen


def is_offer_question(message: str) -> bool:
    return (len(message) <= 60 and bool(OFFER_WORDS.search(message))
            and not DETAIL_WORDS.search(message))


# "Where is my order?" in any form: show the order form (no AI call, and the
# order number / phone are typed into the form, never into the AI chat).
TRACK_WORDS = re.compile(
    r"track|\border\s*(status|update|details?)|(where|status|enga|eppo|when).{0,25}(order|parcel|courier)"
    r"|(order|parcel|courier).{0,25}(status|enga|eppo|varum|vanthucha|reach|delivered|late)"
    r"|ஆர்டர்.{0,20}(நிலை|எங்கே|எப்போ)", re.I)


# "Cancel my order" gets the fixed request steps, never the order form.
CANCEL_WORDS = re.compile(r"cancel|கேன்சல்|ரத்து", re.I)
ORDER_WORDS = re.compile(r"order|item|saree|product|parcel|ஆர்டர்|சேலை|^\W*cancel", re.I)
# Asking whether it IS cancelled, or cancelling something else, is for the AI.
NOT_CANCEL_REQUEST = re.compile(
    r"^\s*(is|was|why|has|did)\b|cancel\s*(aa?gi|aay?i|aach)|video|call|booking|don'?t|do not|vendaa?m", re.I)


def is_cancel_request(message: str) -> bool:
    return (len(message) <= 100 and bool(CANCEL_WORDS.search(message) and ORDER_WORDS.search(message))
            and not NOT_CANCEL_REQUEST.search(message))


# Returns, complaints and bulk orders need the AI to understand them first.
NOT_TRACKING = re.compile(
    r"return|exchange|refund|replace|cancel|damage|wrong|defect|complain|bulk|wholesale|custom"
    r"|ரிட்டர்ன்|எக்ஸ்சேஞ்ச்|திருப்ப|மாற்ற", re.I)
DETAIL_ASK = re.compile(r"order\s*details?|ஆர்டர்\s*விவர", re.I)


# "Where can I order?" is someone who wants to buy, not an existing order.
BUYING = re.compile(
    r"\b(can|could|do|should|shall|may)\s+(i|we)\s+(order|buy)\b|\b(how|where|want)\s+to\s+(order|buy)\b"
    r"|\border\s+(panna(num|la+m|la+ma+)?|pann[au]radhu|pannuvathu)(?!\w)"
    r"|ஆர்டர்\s*(செய்ய|செய்வது|பண்ண|பண்ணலாம்|பண்றது)", re.I)


def is_track_question(message: str) -> bool:
    return (len(message) <= 80 and bool(TRACK_WORDS.search(message) or DETAIL_ASK.search(message))
            and not NOT_TRACKING.search(message) and not BUYING.search(message))


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str = Field(min_length=1, max_length=100)
    action: str | None = Field(default=None, max_length=20)  # Quick Link taps
    lang: str | None = Field(default=None, max_length=10)


class ChatResponse(BaseModel):
    reply: str
    products: list
    quick_replies: list[str]
    collections: list = []
    stores: list = []
    tailoring: list = []  # price card for stitching questions
    order_form: bool = False  # the chat shows the order form
    order_purpose: str = "track"  # track | details | return | exchange


def describe_match(result: dict) -> str:
    """Tell the agent (in text) what the photo search found."""
    if not result["products"]:
        return "[The customer sent a photo. No close match was found in the in-stock catalogue.]"
    items = "; ".join(
        f"{p['title']} (Rs.{p['price']}, {p['product_url']})" for p in result["products"]
    )
    kind = "exact" if result["match_type"] == "exact" else "similar, not exact"
    return (
        f"[The customer sent a photo. Visual search found these in-stock products, best first, "
        f"match is {kind}: {items}. Product cards are shown to the customer."
        + ("" if kind == "exact" else " These are look-alikes: never say any of them is the saree in the photo.")
        + "]"
    )


def run_agent(message: str, session_id: str, history: list, action: str | None = None,
              lang: str | None = None):
    cards: dict = {}
    reply, products, quick_replies, history = chat_with_agent(message, history, action, cards, lang)
    shrink_old_results(history)
    store.save_session(session_id, trim_history(history))
    return reply, products, quick_replies, cards


class Feedback(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    message_id: str = Field(min_length=1, max_length=100)
    helpful: bool
    question: str = Field(default="", max_length=1000)
    reply: str = Field(default="", max_length=2000)


@app.post("/api/feedback")
def feedback(vote: Feedback, http: Request):
    ip = (http.headers.get("x-real-ip") or http.headers.get("x-forwarded-for", "")).split(",")[0]
    if not store.allow(f"feedback:{ip or vote.session_id}", 30, 60):
        return {"saved": False}  # a vote is optional: never show an error for it
    return {"saved": store.save_feedback(**vote.model_dump())}


class OrderLookup(BaseModel):
    order_number: str = Field(min_length=1, max_length=20)
    phone: str = Field(min_length=4, max_length=20)  # last 4 digits (a full number also works)
    session_id: str = Field(default="", max_length=100)  # so the admin chat shows this check
    lang: str | None = Field(default=None, max_length=10)


@app.post("/api/order-status")
def order_status(body: OrderLookup, http: Request):
    """Order status for the "Track my order" form. Never sent to the AI. The check is
    saved in that customer's chat, so the admin can see what they typed and got.

    A wrong order number and a wrong phone give the same answer, so nobody can
    use this to find out which order numbers exist."""
    number = re.sub(r"\D", "", body.order_number)
    ip = client_ip(http)
    if not number or not (
            store.allow(f"track:ip:{ip}", 6, 60) and store.allow(f"track:ip:{ip}", 40, 86400)
            and store.allow(f"track:order:{number}", 10, 3600)):
        return {"status": "limited"}
    result = orders.lookup(number, body.phone) if orders.configured() else {"status": "unavailable"}
    admin.log_order_check(body.session_id, number, re.sub(r"\D", "", body.phone)[-4:], body.lang, result)
    return result


@app.get("/api/health")
def health():
    return {"status": "ok", "database": store.db() is not None}


# Plain "def" (not async): FastAPI runs it in a thread, so a slow Gemini call
# does not block other requests.
@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest, http: Request):
    message = request.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Message is empty.")

    if not within_limits(http, request.session_id, "chat"):
        return limited_response("user", request.lang)

    if not request.action:
        request.lang = typed_language(message, request.lang)
    lang = request.lang or "en"
    if not request.action and lang in replies.CANCEL and is_cancel_request(message):
        history, note = store.load_session(request.session_id)
        history += [types.Content(role="user", parts=[types.Part(text=message)]),
                    types.Content(role="model", parts=[types.Part(text=replies.CANCEL[lang])])]
        store.save_session(request.session_id, trim_history(history), note)
        return ChatResponse(reply=replies.CANCEL[lang], products=[],
                            quick_replies=replies.next_chips(lang, "cancel"))

    if request.action == "track" or (not request.action and is_track_question(message)):
        lang = request.lang or "en"
        purpose = "details" if DETAIL_ASK.search(message) else "track"
        return ChatResponse(reply=replies.TRACK.get(lang, replies.TRACK["en"]), products=[],
                            quick_replies=replies.next_chips(lang, purpose), order_form=True,
                            order_purpose=purpose)

    # A follow-up like "price enna?" needs to know which photo was sent.
    history, note = store.load_session(request.session_id)
    history = trim_history(history)  # older sessions saved with the 30 item window shrink now
    action = request.action or ("offers" if is_offer_question(message) else None)
    if note and not action:
        message = f"{note}\nCustomer's message: {message}"

    try:
        # Button taps: fixed reply, no AI call. It is still added to the chat memory.
        lang = request.lang or "en"
        if action in replies.QUICK["en"] and lang in replies.QUICK:
            products, cards = [], {}
            _quick_link(action, products, cards)
            text, chips = replies.quick_text(lang, action, bool(products))
            history += [types.Content(role="user", parts=[types.Part(text=request.message + shown_note(products))]),
                        types.Content(role="model", parts=[types.Part(text=text)])]
            store.save_session(request.session_id, trim_history(history), note)
            return ChatResponse(reply=text, products=products, quick_replies=chips, **cards)
        # Everything below needs the AI, so the shared hourly / daily caps apply here only.
        if not ai_capacity_left():
            return limited_response("busy", request.lang)
        reply, products, quick_replies, cards = run_agent(
            message, request.session_id, history, action, request.lang)
    except Exception:  # missing API key, bug, anything: never show a raw error
        log.exception("chat failed")  # full error goes to the Vercel logs
        return busy_response()

    return ChatResponse(reply=reply, products=products, quick_replies=quick_replies, **cards)


@app.post("/api/chat/image", response_model=ChatResponse)
def chat_image(
    http: Request,
    file: UploadFile = File(...),
    session_id: str = Form(..., min_length=1, max_length=100),
    message: str = Form("", max_length=1000),
    lang: str = Form("", max_length=10),
):
    if not within_limits(http, session_id, "photo"):
        return limited_response("user", lang)
    data = file.file.read(visual_search.MAX_UPLOAD + 1)
    if len(data) > visual_search.MAX_UPLOAD:
        return busy_response("That image is too large. Please send a photo under 6 MB.")
    # Checked before any AI work, so a rejected file costs nothing and uses no cap.
    if not visual_search.is_allowed_image(data, file.content_type, file.filename):
        return busy_response("Please upload a JPG, PNG or WEBP photo.")
    try:
        jpeg = visual_search.to_jpeg(data, quality=75)  # max 1024 px, JPEG 75%: what the AI sees
    except Exception:
        return busy_response("Please upload a JPG, PNG or WEBP photo.")
    if not ai_capacity_left():  # photo search uses the vision and embedding AI
        return limited_response("busy", lang)
    try:
        cropped = visual_search.crop_product(jpeg)
        result = visual_search.search(visual_search.embed(cropped))
    except Exception:
        log.exception("visual search failed")
        return busy_response(
            "Sorry, photo search is busy right now. Please try again in a few seconds, "
            "or tell me what you are looking for in words."
        )

    note = describe_match(result)
    text = message.strip()
    lang = typed_language(text, lang)
    history, _ = store.load_session(session_id)
    history = trim_history(history)
    if text:
        try:
            reply, products, quick_replies, cards = run_agent(
                f"{note}\nCustomer's message: {text}", session_id, history, lang=lang
            )
            # Only look-alikes were found, and the agent picked among them: say so in
            # fixed words and show every look-alike, not one presented as "that saree".
            shown = {p["title"] for p in result["products"]}
            if (result["match_type"] == "similar" and products and not cards
                    and {p["title"] for p in products} <= shown):
                reply = replies.PHOTO.get(lang, {}).get("similar", result["reply"])
                products = result["products"]
            # If the agent ran its own search (e.g. "under 1000"), show those instead.
            return ChatResponse(
                reply=reply,
                products=products or result["products"],
                quick_replies=quick_replies,
                **cards,
            )
        except Exception:
            log.exception("agent failed, returning the photo matches only")

    store.save_session(session_id, history, note)
    return ChatResponse(
        reply=replies.PHOTO.get(lang, {}).get(result["match_type"], result["reply"]),
        products=result["products"], quick_replies=result["quick_replies"]
    )