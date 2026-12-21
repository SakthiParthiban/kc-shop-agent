"""
store.py - MongoDB storage: chat sessions, rate limits and leads.

Env vars:
  MONGODB_URI       required in production
  LEAD_WEBHOOK_URL  optional (n8n webhook that alerts the staff)
If the database is unreachable the chat still works, without memory or limits.
"""
import logging
import os
import time
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv
from google.genai import types
from pymongo import MongoClient, ReturnDocument

load_dotenv()
log = logging.getLogger("store")
_db = None


def db():
    global _db
    if _db is None:
        uri = os.getenv("MONGODB_URI")
        if not uri:
            return None
        database = MongoClient(uri, serverSelectionTimeoutMS=3000, timeoutMS=4000)["kc_agent"]
        database.sessions.create_index("expire_at", expireAfterSeconds=0)
        database.limits.create_index("expire_at", expireAfterSeconds=0)
        _db = database
    return _db


def _now():
    return datetime.now(timezone.utc)


def load_session(session_id: str) -> tuple[list, str]:
    """(Gemini history, pending photo note)."""
    try:
        if db() is not None:
            doc = db().sessions.find_one({"_id": session_id, "expire_at": {"$gt": _now()}})
            if doc:
                history = [types.Content.model_validate_json(h) for h in doc.get("history", [])]
                return history, doc.get("note", "")
    except Exception:
        log.exception("load_session failed")
    return [], ""


def save_session(session_id: str, history: list, note: str = "") -> None:
    try:
        if db() is not None:
            db().sessions.replace_one(
                {"_id": session_id},
                {"history": [c.model_dump_json(exclude_none=True) for c in history],
                 "note": note, "expire_at": _now() + timedelta(hours=24)},
                upsert=True)
    except Exception:
        log.exception("save_session failed")


def allow(key: str, limit: int, window: int) -> bool:
    """Count one hit. False when `key` passed `limit` hits in this window (seconds)."""
    try:
        if db() is None:
            return True
        slot = int(time.time() // window)
        doc = db().limits.find_one_and_update(
            {"_id": f"{key}:{window}:{slot}"},
            {"$inc": {"n": 1},
             "$setOnInsert": {"expire_at": _now() + timedelta(seconds=window * 2)}},
            upsert=True, return_document=ReturnDocument.AFTER)
        return doc["n"] <= limit
    except Exception:
        log.exception("rate limit check failed")
        return True


def save_feedback(session_id: str, message_id: str, helpful: bool,
                  question: str, reply: str) -> bool:
    """One vote per reply; tapping the other button changes it."""
    try:
        if db() is None:
            return False
        db().feedback.update_one(
            {"_id": f"{session_id}:{message_id}"},
            {"$set": {"helpful": helpful, "question": question, "reply": reply, "at": _now()}},
            upsert=True)
        return True
    except Exception:
        log.exception("save_feedback failed")
        return False


def save_lead(name: str, phone: str, interest: str) -> bool:
    """True only if the lead is really stored. The same request is stored once."""
    try:
        if db() is None:
            return False
        result = db().leads.update_one(
            {"phone": phone, "interest": interest, "status": "new"},
            {"$setOnInsert": {"name": name, "created_at": _now()}},
            upsert=True)
    except Exception:
        log.exception("save_lead failed")
        return False
    webhook = os.getenv("LEAD_WEBHOOK_URL")
    if webhook and result.upserted_id:
        try:
            requests.post(webhook, json={"name": name, "phone": phone, "interest": interest},
                          timeout=3).raise_for_status()
        except requests.RequestException:
            log.exception("lead alert failed (lead is saved)")
    return True