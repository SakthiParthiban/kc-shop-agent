"""Visual search: customer uploads a photo/screenshot -> matching products.

1) Build the index once (and again after sync_products.py):
       python visual_search.py
2) Mount the endpoint in api.py:
       from visual_search import router as image_router
       app.include_router(image_router)

Needs: google-genai pillow python-multipart fastapi python-dotenv
"""
import io
import json
import logging
import math
import os
import sqlite3
import time
import urllib.request
from array import array
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, File, HTTPException, UploadFile
from google import genai
from google.genai import types
from PIL import Image, ImageOps

import shopify_live

load_dotenv()
log = logging.getLogger("visual_search")

DB_PATH = Path(__file__).with_name("catalog.db")
EMBED_MODEL = "gemini-embedding-2"
VISION_MODEL = "gemini-3.5-flash-lite"
DIMS = 768
MAX_UPLOAD = 6 * 1024 * 1024

# Starting guesses. Calibrate with your own test photos (watch the logged scores).
EXACT_SCORE = float(os.getenv("VS_EXACT_SCORE", "0.90"))
SIMILAR_SCORE = float(os.getenv("VS_SIMILAR_SCORE", "0.70"))

_client = None


def client():
    global _client
    if _client is None:
        _client = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"],
            http_options=types.HttpOptions(timeout=30_000),  # 30 seconds
        )
    return _client


def to_jpeg(data: bytes, max_side: int = 1024) -> bytes:
    """Validate, auto-rotate and shrink any image into a clean JPEG."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((max_side, max_side))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()


def crop_product(jpeg: bytes) -> bytes:
    """Screenshots carry app UI/text. Crop to the clothing; keep original on failure."""
    prompt = (
        "Find the main clothing or textile product in this image, ignoring app UI, "
        'captions and buttons. Return JSON {"box_2d": [ymin, xmin, ymax, xmax]} '
        'scaled 0-1000, or {"box_2d": null} if there is no such product.'
    )
    try:
        res = client().models.generate_content(
            model=VISION_MODEL,
            contents=[types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), prompt],
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        box = json.loads(res.text).get("box_2d")
        if not box:
            return jpeg
        img = Image.open(io.BytesIO(jpeg))
        w, h = img.size
        y1, x1, y2, x2 = box
        area = (int(x1 * w / 1000), int(y1 * h / 1000), int(x2 * w / 1000), int(y2 * h / 1000))
        if area[2] - area[0] < 100 or area[3] - area[1] < 100:
            return jpeg
        out = io.BytesIO()
        img.crop(area).save(out, "JPEG", quality=90)
        return out.getvalue()
    except Exception:
        log.exception("crop failed, using full image")
        return jpeg


def embed(jpeg: bytes) -> list[float]:
    res = client().models.embed_content(
        model=EMBED_MODEL,
        contents=[types.Part.from_bytes(data=jpeg, mime_type="image/jpeg")],
        config=types.EmbedContentConfig(output_dimensionality=DIMS),
    )
    vec = res.embeddings[0].values
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute(
        "CREATE TABLE IF NOT EXISTS product_embeddings "
        "(product_id TEXT PRIMARY KEY, image_url TEXT, vec BLOB)"
    )
    return con


def build_index() -> None:
    """Embed every product image. Resumable: skips images already indexed."""
    con = connect()
    done = {r["product_id"]: r["image_url"] for r in con.execute("SELECT * FROM product_embeddings")}
    rows = con.execute("SELECT id, title, image_url FROM products WHERE image_url <> ''").fetchall()
    failed = 0
    for i, row in enumerate(rows, 1):
        pid = str(row["id"])
        if done.get(pid) == row["image_url"]:
            continue
        for attempt in range(4):
            try:
                url = row["image_url"]
                if url.startswith("//"):
                    url = "https:" + url
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    vec = embed(to_jpeg(r.read()))
                con.execute(
                    "INSERT OR REPLACE INTO product_embeddings VALUES (?, ?, ?)",
                    (pid, row["image_url"], array("f", vec).tobytes()),
                )
                con.commit()
                print(f"[{i}/{len(rows)}] {row['title']}")
                break
            except Exception as exc:
                wait = 5 * 2**attempt
                print(f"  retry in {wait}s: {exc}")
                time.sleep(wait)
        else:
            failed += 1
    print(f"Done. Failed: {failed} (run again to retry)")
    con.close()


def search(query_vec: list[float], limit: int = 6) -> dict:
    con = connect()
    rows = con.execute("SELECT product_id, vec FROM product_embeddings").fetchall()
    con.close()

    ranked = []
    for row in rows:
        vec = array("f")
        vec.frombytes(row["vec"])
        ranked.append((sum(a * b for a, b in zip(query_vec, vec)), int(row["product_id"])))
    ranked.sort(reverse=True)

    # Embeddings are stored; price and stock come live from Shopify.
    live = shopify_live.by_ids([pid for _, pid in ranked[:30]])
    scored = [(s, live[pid]) for s, pid in ranked[:30] if pid in live and live[pid]["available"]]
    log.warning("top scores: %s", [(round(s, 3), p["title"]) for s, p in scored[:3]])

    if not scored or scored[0][0] < SIMILAR_SCORE:
        return {
            "match_type": "none",
            "reply": "I couldn't find a close match for this in our in-stock collection. "
                     "Our team can check it for you on a video call.",
            "products": [],
            "quick_replies": ["Video Call Shopping", "Browse Collections"],
        }

    best_score, best = scored[0]
    # Best match first, then the rest of its category ("that collection").
    same = [p for s, p in scored[1:] if p["category"] == best["category"] and s >= SIMILAR_SCORE]
    exact = best_score >= EXACT_SCORE
    reply = (
        f"Found it! This looks like our {best['title']}. Here are more from the same collection."
        if exact
        else "I couldn't find the exact piece, but these are the closest ones we have in stock."
    )
    return {
        "match_type": "exact" if exact else "similar",
        "reply": reply,
        "products": [best, *same][:limit],
        "quick_replies": ["Video Call Shopping", "Shipping Info"],
    }


router = APIRouter()


@router.post("/api/chat/image")
def chat_image(file: UploadFile = File(...)):
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Image is too large (max 6 MB).")
    try:
        jpeg = to_jpeg(data)
    except Exception:
        raise HTTPException(415, "Please upload a JPG, PNG or WEBP image.")
    try:
        return search(embed(crop_product(jpeg)))
    except Exception:
        log.exception("visual search failed")
        raise HTTPException(502, "Image search is unavailable right now. Please try again.")


if __name__ == "__main__":
    build_index()