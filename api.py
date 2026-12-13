"""
api.py
======
FastAPI server for the K. Chinnadurai & Co React frontend.

Setup:
    pip install fastapi uvicorn pydantic google-genai python-dotenv
Run:
    uvicorn api:app --reload --port 8000
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agent import chat_with_agent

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

    cards: dict = {}
    try:
        reply, products, quick_replies, history = chat_with_agent(
            message, sessions.get(request.session_id, []), request.action, cards
        )
    except RuntimeError as error:  # e.g. GEMINI_API_KEY missing
        raise HTTPException(status_code=500, detail=str(error))

    sessions[request.session_id] = history
    return ChatResponse(reply=reply, products=products, quick_replies=quick_replies, **cards)