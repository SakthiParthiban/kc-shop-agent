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
    sessions[session_id] = history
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
    except RuntimeError as error:  # e.g. GEMINI_API_KEY missing
        raise HTTPException(status_code=500, detail=str(error))

    return ChatResponse(reply=reply, products=products, quick_replies=quick_replies, **cards)


@app.post("/api/chat/image", response_model=ChatResponse)
def chat_image(
    file: UploadFile = File(...),
    session_id: str = Form(..., min_length=1, max_length=100),
    message: str = Form("", max_length=1000),
):
    data = file.file.read(visual_search.MAX_UPLOAD + 1)
    if len(data) > visual_search.MAX_UPLOAD:
        raise HTTPException(413, "Image is too large (max 6 MB).")
    try:
        jpeg = visual_search.to_jpeg(data)
    except Exception:
        raise HTTPException(415, "Please upload a JPG, PNG or WEBP image.")
    try:
        cropped = visual_search.crop_product(jpeg)
        result = visual_search.search(visual_search.embed(cropped))
    except Exception:
        log.exception("visual search failed")
        raise HTTPException(502, "Image search is unavailable right now.")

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

    photo_notes[session_id] = note
    return ChatResponse(
        reply=result["reply"], products=result["products"], quick_replies=result["quick_replies"]
    )