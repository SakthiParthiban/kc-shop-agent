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

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import visual_search
from agent import chat_with_agent

log = logging.getLogger("api")

app = FastAPI(title="K. Chinnadurai & Co AI Concierge")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "*"],
    allow_credentials=False,  # must stay False while "*" is allowed
    allow_methods=["*"],
    allow_headers=["*"],
)

# session_id -> Gemini chat history (in memory: cleared on server restart)
sessions: dict[str, list] = {}
# session_id -> what the last photo matched, when it was sent without any text
photo_notes: dict[str, str] = {}

MAX_SESSIONS = 500       # oldest chats are dropped after this (memory safety)
MAX_HISTORY_ITEMS = 30   # old messages are trimmed (fewer tokens, faster reply)

BUSY_REPLY = (
    "Sorry, our assistant is a little busy right now. Please send your message "
    "again in a few seconds, or message us on WhatsApp at +91 94882 02320."
)
BUSY_CHIPS = ["Try again", "Video Call Shopping", "Showroom details"]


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


def trim_history(history: list) -> list:
    """Keep only the latest messages, cutting at a safe turn boundary."""
    if len(history) <= MAX_HISTORY_ITEMS:
        return history
    trimmed = history[-MAX_HISTORY_ITEMS:]
    for i, content in enumerate(trimmed):
        if _starts_a_turn(content):
            return trimmed[i:]
    return []  # no safe start found: begin a fresh chat rather than break it


def remember(store: dict, key: str, value) -> None:
    """Save into a session dict and drop the oldest entries when it is full."""
    store.pop(key, None)  # re-insert so active chats stay newest
    store[key] = value
    while len(store) > MAX_SESSIONS:
        store.pop(next(iter(store)))


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str = Field(min_length=1, max_length=100)
    action: str | None = Field(default=None, max_length=20)  # Quick Link taps


class ChatResponse(BaseModel):
    reply: str
    products: list
    quick_replies: list[str]
    collections: list = []
    stores: list = []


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
        f"match is {kind}: {items}. Product cards are shown to the customer.]"
    )


def run_agent(message: str, session_id: str, action: str | None = None):
    cards: dict = {}
    reply, products, quick_replies, history = chat_with_agent(
        message, sessions.get(session_id, []), action, cards
    )
    remember(sessions, session_id, trim_history(history))
    return reply, products, quick_replies, cards


@app.get("/api/health")
def health():
    return {"status": "ok"}


# Plain "def" (not async): FastAPI runs it in a thread, so a slow Gemini call
# does not block other requests.
@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    message = request.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Message is empty.")

    # A follow-up like "price enna?" needs to know which photo was sent.
    note = photo_notes.pop(request.session_id, None)
    if note and not request.action:
        message = f"{note}\nCustomer's message: {message}"

    try:
        reply, products, quick_replies, cards = run_agent(message, request.session_id, request.action)
    except Exception:  # missing API key, bug, anything: never show a raw error
        log.exception("chat failed")  # full error goes to the Vercel logs
        if note:
            remember(photo_notes, request.session_id, note)  # keep the photo context
        return busy_response()

    return ChatResponse(reply=reply, products=products, quick_replies=quick_replies, **cards)


@app.post("/api/chat/image", response_model=ChatResponse)
def chat_image(
    file: UploadFile = File(...),
    session_id: str = Form(..., min_length=1, max_length=100),
    message: str = Form("", max_length=1000),
):
    data = file.file.read(visual_search.MAX_UPLOAD + 1)
    if len(data) > visual_search.MAX_UPLOAD:
        return busy_response("That image is too large. Please send a photo under 6 MB.")
    try:
        jpeg = visual_search.to_jpeg(data)
    except Exception:
        return busy_response("Please upload a JPG, PNG or WEBP image.")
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
    if text:
        try:
            reply, products, quick_replies, cards = run_agent(
                f"{note}\nCustomer's message: {text}", session_id
            )
            photo_notes.pop(session_id, None)
            # If the agent ran its own search (e.g. "under 1000"), show those instead.
            return ChatResponse(
                reply=reply,
                products=products or result["products"],
                quick_replies=quick_replies,
                **cards,
            )
        except Exception:
            log.exception("agent failed, returning the photo matches only")

    remember(photo_notes, session_id, note)
    return ChatResponse(
        reply=result["reply"], products=result["products"], quick_replies=result["quick_replies"]
    )