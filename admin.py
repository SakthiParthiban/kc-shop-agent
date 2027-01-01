"""Admin API for the React admin panel: chat logging, login, stats and agent settings."""
import base64, csv, hashlib, hmac, io, json, os, re, sqlite3, time
from pathlib import Path
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

from bson import ObjectId
from bson.codec_options import CodecOptions
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

import store

router = APIRouter(prefix="/api/admin")
IST = timezone(timedelta(hours=5, minutes=30))
now = lambda: datetime.now(timezone.utc)


def db():
    try:
        base = store.db()
    except Exception as error:  # a clear message instead of a bare 500
        print("admin MongoDB error:", error)
        raise HTTPException(503, f"MongoDB connection failed ({type(error).__name__}). See the backend terminal.")
    if base is None:
        raise HTTPException(503, "MONGODB_URI is not set")
    return base.client.get_database(base.name, codec_options=CodecOptions(tz_aware=True))


# ---------- logging (store.sessions expires in 24h, so keep a lasting copy) ----------
def ref_of(session_id):
    """Short code put in product links, so the real session id never appears in a URL."""
    return hashlib.sha256(session_id.encode()).hexdigest()[:16]


def categories_of(titles):
    try:
        path = (Path(__file__).parent / "catalog.db").as_posix()
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            rows = [con.execute("SELECT category FROM products WHERE title=?", (t,)).fetchone() for t in titles]
        finally:
            con.close()
        return sorted({r[0] for r in rows if r and r[0]})
    except sqlite3.Error:
        return []


BUDGET = re.compile(r"(?:under|below|within|budget|upto|up to)\D{0,6}(\d[\d,]{2,})|(\d[\d,]{2,})\s*(?:kulla|ku kulla|க்குள்)", re.I)


def budget_of(text):
    found = BUDGET.search(text)
    if not found:
        return None
    amount = int((found[1] or found[2]).replace(",", ""))
    for limit in (500, 1000, 1500, 2500, 5000, 10000):
        if amount <= limit:
            return f"Up to ₹{limit}"
    return "Above ₹10000"


def location_of(scope):
    """City and state that Vercel works out from the visitor's IP (live only). The IP is not saved."""
    headers = dict(scope.get("headers") or [])
    read = lambda name: unquote(headers.get(name, b"").decode("latin-1"))[:80]
    place = {"city": read(b"x-vercel-ip-city"), "region": read(b"x-vercel-ip-country-region"),
             "country": read(b"x-vercel-ip-country")}
    return place if place["city"] else {}


def log_chat(path, req, res, status, ms, location=None):
    sid = str(req.get("session_id") or "unknown")[:100]
    if sid.startswith("admin-test"):
        return
    reply = str(res.get("reply") or "")[:4000]
    failed = status >= 400 or reply.startswith("Sorry")
    products = [{"title": str(p.get("title", ""))[:200], "price": p.get("price"),
                 **{k: p[k] for k in ("image_url", "product_url", "compare_at_price") if p.get(k)}}
                for p in res.get("products") or [] if isinstance(p, dict)]
    turn = {"at": now(), "user": str(req.get("message") or "")[:1000], "reply": reply,
            "products": products, "failed": failed, "ms": ms,
            "photo": path.endswith("/image"), "budget": budget_of(str(req.get("message") or "")),
            # a photo's first match is the closest one to what was searched
            "categories": categories_of([p["title"] for p in (products[:1] if path.endswith("/image") else products)])}
    # everything else the customer saw, so the admin can show the same screen
    turn.update({k: res[k] for k in ("quick_replies", "collections", "stores", "tailoring",
                                     "order_form", "order_purpose") if res.get(k)})
    turn["lang"] = str(req.get("lang") or "en")[:10]
    if req.get("image"):
        turn["image"] = req["image"]
    fields = {"updated": now(), "ref": ref_of(sid), "lang": str(req.get("lang") or "en")[:10]}
    if location:
        fields["location"] = location
    db().conversations.update_one({"_id": sid}, {
        "$push": {"messages": {"$each": [turn], "$slice": -200}},
        "$set": fields}, upsert=True)
    if failed:
        db().system_logs.insert_one({"at": now(), "path": path, "status": status, "session_id": sid})


def log_order_check(sid, number, last4, lang, result):
    """One order form submit, added to an existing chat. Never breaks the lookup."""
    if not sid or sid.startswith("admin-test"):
        return
    replies = {"ok": "Order found. The customer saw these details.",
               "not_found": "No match: wrong order number or phone digits.",
               "unavailable": "Order check did not work (Shopify error or token missing)."}
    turn = {"at": now(), "user": f"Order form: order {number}, phone ending {last4}",
            "reply": replies.get(result["status"], result["status"]), "products": [],
            "failed": result["status"] == "unavailable", "ms": 0, "lang": str(lang or "en")[:10],
            "order_check": result}
    try:
        db().conversations.update_one({"_id": sid}, {
            "$push": {"messages": {"$each": [turn], "$slice": -200}}, "$set": {"updated": now()}})
        if turn["failed"]:  # so the System page lists it too
            db().system_logs.insert_one({"at": now(), "path": "/api/order-status", "status": 200, "session_id": sid})
    except Exception as error:
        print("admin order log failed:", type(error).__name__)


def thumbnail(body: bytes) -> str:
    """A small copy of the customer's photo, so the admin chat can show it."""
    found = re.search(rb'name="file"; filename="[^\r\n]*\r\n(?:[^\r\n]+\r\n)*\r\n(.*?)\r\n--', body, re.S)
    if not found:
        return ""
    try:
        import visual_search
        small = visual_search.to_jpeg(found[1], max_side=360, quality=65)
    except Exception:  # not a picture we accept
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(small).decode()


class ChatLogger:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").rstrip("/")
        if scope.get("method") != "POST" or path not in ("/api/chat", "/api/chat/image"):
            return await self.app(scope, receive, send)
        req, res, status, start = bytearray(), bytearray(), [500], time.time()

        async def rx():
            message = await receive()
            if len(req) < 7_000_000:
                req.extend(message.get("body", b""))
            return message

        held = []

        async def tx(message):
            if message["type"] == "http.response.start":
                status[0] = message["status"]
                held.append(message)
                return
            elif message["type"] == "http.response.body":
                res.extend(message.get("body", b""))
                if not message.get("more_body"):  # before the last chunk: Vercel may freeze after it
                    try:
                        try:
                            q = json.loads(req)
                        except ValueError:  # multipart photo upload
                            q = {n.decode(): v.decode("utf-8", "ignore") for n, v in re.findall(
                                rb'name="(session_id|message|lang)"\r\n\r\n(.*?)\r\n--', bytes(req), re.S)}
                        if path.endswith("/image"):
                            q["message"] = f"[Photo] {q.get('message', '')}".strip()
                            q["image"] = thumbnail(bytes(req))
                        await run_in_threadpool(log_chat, path, q, json.loads(res), status[0],
                                                int((time.time() - start) * 1000), location_of(scope))
                    except Exception as error:  # logging must never break the chat
                        print("admin log failed:", type(error).__name__)
                    body = bytes(res)
                    try:
                        data = json.loads(body)
                        sid = str(q.get("session_id") or "")
                        for p in data.get("products") or []:
                            url = p.get("product_url")
                            if url and sid and not sid.startswith("admin-test"):
                                p["product_url"] = f"{url}{'&' if '?' in url else '?'}kc_ref={ref_of(sid)}"
                        if data.get("collections") and sid and not sid.startswith("admin-test"):
                            data["collections"] = [{**c, "url": f"{c['url']}?kc_ref={ref_of(sid)}"}
                                                   for c in data["collections"]]
                        body = json.dumps(data, ensure_ascii=False).encode()
                    except Exception as error:
                        print("admin link tag failed:", type(error).__name__)
                    start_message = held[0]
                    start_message["headers"] = [h for h in start_message["headers"] if h[0].lower() != b"content-length"
                                                ] + [(b"content-length", str(len(body)).encode())]
                    await send(start_message)
                    await send({"type": "http.response.body", "body": body})
                return

        await self.app(scope, rx, tx)


# ---------- settings used by agent.py ----------
def agent_extra_instructions() -> str:
    try:
        base = store.db()
        c = (base.agent_configs.find_one({"_id": "main"}) if base is not None else None) or {}
    except Exception:
        return ""
    parts = [("EXTRA INSTRUCTIONS FROM STORE ADMIN", "instructions"),
             ("BRAND NOTES", "brand"), ("FAQ", "faq")]
    return "".join(f"\n\n{title}:\n{c[key]}" for title, key in parts if c.get(key))


# ---------- login ----------
def sign(data):
    secret = os.getenv("ADMIN_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(503, "Set ADMIN_SECRET (32+ characters)")
    return hmac.new(secret.encode(), data.encode(), hashlib.sha256).hexdigest()


@router.post("/login")
def login(http: Request, email: str = Body(..., max_length=200), password: str = Body(..., max_length=200)):
    ip = (http.headers.get("x-real-ip") or http.headers.get("x-forwarded-for", "")).split(",")[0]
    if not store.allow(f"login:{ip}", 5, 60):
        raise HTTPException(429, "Too many attempts. Wait a minute.")
    # Any email can sign in; the password alone decides access and role.
    for role, var in (("tech", "TECH_PASSWORD"), ("management", "ADMIN_PASSWORD")):
        expected = os.getenv(var, "")
        if expected and hmac.compare_digest(password.encode(), expected.encode()):
            payload = f"{role}.{int(time.time()) + 8 * 3600}"
            return {"token": f"{payload}.{sign(payload)}", "role": role}
    raise HTTPException(401, "Wrong email or password")


def user(authorization: str = Header("")):
    try:
        role, exp, sig = authorization.removeprefix("Bearer ").split(".")
        if hmac.compare_digest(sig.encode(), sign(f"{role}.{exp}").encode()) and int(exp) > time.time():
            return role
    except ValueError:
        pass
    raise HTTPException(401, "Login required")


def tech(role=Depends(user)):
    if role != "tech":
        raise HTTPException(403, "Technical admin only")
    return role


# ---------- data ----------
TERMS = {
    "Colours": "red green blue yellow pink black white maroon gold purple orange".split(),
    "Fabrics": "silk cotton linen georgette chiffon organza kanchipuram banarasi".split(),
    "Occasions": "wedding bridal festival party office casual pongal diwali reception".split(),
}


def catalogue():
    """title or URL handle -> photo and link, so the admin can show products as pictures."""
    rows = []
    try:  # includes sold-out items that old chats mention
        con = sqlite3.connect(f"file:{(Path(__file__).parent / 'catalog.db').as_posix()}?mode=ro", uri=True)
        rows = con.execute("SELECT title, image_url, product_url FROM products").fetchall()
        con.close()
    except sqlite3.Error:
        pass
    try:  # live data is newer, so it wins
        import shopify_live
        rows += [(p["title"], p["image_url"], p["product_url"]) for p in shopify_live.all_in_stock()]
    except Exception as error:
        print("admin catalogue:", type(error).__name__)
    found = {}
    for title, image, url in rows:
        item = {"title": title, "image": image, "url": url}
        found[title] = found[(url or "").rstrip("/").split("/")[-1]] = item
    return found


@router.get("/stats")
def stats(days: int = 30, role=Depends(user)):
    since = now() - timedelta(days=max(1, min(days, 365)))
    daily, langs, top = Counter(), Counter(), Counter()
    terms = {k: Counter() for k in TERMS}
    chats = turns = failed = photos = 0
    daily_chats = Counter()
    categories, budgets, photo_top = Counter(), Counter(), Counter()
    cities, states, countries = Counter(), Counter(), Counter()
    for c in db().conversations.find({"updated": {"$gte": since}}).sort("updated", -1).limit(5000):
        messages = [m for m in c["messages"] if m["at"] >= since]
        chats += 1
        turns += len(messages)
        daily_chats.update({m["at"].astimezone(IST).strftime("%Y-%m-%d") for m in messages})
        langs[c.get("lang", "en")] += 1
        place = c.get("location")
        if place:  # codes like IN and IN-TN; the admin page turns them into names
            country = place["country"]
            state = f'{country}-{place["region"]}' if country and place["region"] else ""
            cities[(place["city"], state or country)] += 1
            if state:
                states[state] += 1
            if country:
                countries[country] += 1
        for m in messages:
            daily[m["at"].astimezone(IST).strftime("%Y-%m-%d")] += 1
            failed += m["failed"]
            categories.update(m.get("categories", []))
            if m.get("budget"):
                budgets[m["budget"]] += 1
            if m.get("photo"):
                photos += 1
                photo_top.update(p["title"] for p in m["products"][:1])
            top.update(p["title"] for p in m["products"][:4] if p["title"])
            words = set(re.findall(r"[a-z]+", m["user"].lower()))
            for group, names in TERMS.items():
                terms[group].update(words.intersection(names))
    clicked = Counter(c["title"] for c in db().clicks.find({"at": {"$gte": since}})).most_common(10)
    shop = catalogue()
    return {
        "conversations": chats, "messages": turns, "recommended": sum(top.values()), "failed": failed,
        "up": db().feedback.count_documents({"at": {"$gte": since}, "helpful": True}),
        "down": db().feedback.count_documents({"at": {"$gte": since}, "helpful": False}),
        "whatsapp": len(db().wa_clicks.distinct("ref", {"at": {"$gte": since}})),
        "photos": photos, "categories": categories.most_common(10), "budgets": budgets.most_common(),
        "photo_top": photo_top.most_common(10), "clicked": clicked,
        # sorted with the year, so January comes after December; the chart gets month-day
        "daily": [(d[5:], n) for d, n in sorted(daily.items())],
        "daily_chats": [(d[5:], n) for d, n in sorted(daily_chats.items())],
        "languages": langs.most_common(), "top": top.most_common(10),
        "cities": [[city, area, n] for (city, area), n in cities.most_common(20)],
        "states": states.most_common(20), "countries": countries.most_common(20),
        "located": sum(1 for _ in cities.elements()),
        "terms": {k: v.most_common(8) for k, v in terms.items()},
        "products": {t: shop[t] for t, _ in top.most_common(10) + photo_top.most_common(10) + clicked if t in shop},
    }


@router.get("/conversations")
def conversations(q: str = "", page: int = 0, role=Depends(user)):
    text = re.escape(q[:100])
    query = {"$or": [{"_id": {"$regex": text}},
                     {"messages.user": {"$regex": text, "$options": "i"}}]} if q else {}
    rows = db().conversations.find(query).sort("updated", -1).skip(max(page, 0) * 25).limit(25)
    return [{"id": c["_id"], "lang": c.get("lang"), "updated": c["updated"],
             "count": len(c["messages"]), "first": c["messages"][0]["user"]} for c in rows]


@router.get("/conversations/{sid:path}")
def conversation(sid: str, role=Depends(user)):
    c = db().conversations.find_one({"_id": sid})
    if not c:
        raise HTTPException(404, "No saved chat for this session")
    shop = catalogue()
    for m in c["messages"]:
        m["products"] = [{**shop.get(p["title"], {}), **p} for p in m["products"]]
    return c


@router.get("/export")
def export(role=Depends(user)):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["session", "time_utc", "customer", "agent", "products"])
    safe = lambda s: "'" + s if s.startswith(("=", "+", "-", "@", "\t", "\r")) else s  # CSV injection
    for c in db().conversations.find().sort("updated", -1).limit(2000):
        for m in c["messages"]:
            writer.writerow([safe(c["_id"]), m["at"].isoformat(), safe(m["user"]), safe(m["reply"]),
                             safe("; ".join(p["title"] for p in m["products"]))])
    return Response("\ufeff" + out.getvalue(), media_type="text/csv")


@router.get("/feedback")
def feedback(role=Depends(user)):
    return [{**f, "session_id": f.pop("_id").rsplit(":", 1)[0]}
            for f in db().feedback.find().sort("at", -1).limit(200)]


@router.get("/leads")
def leads(role=Depends(user)):
    return [{**lead, "_id": str(lead["_id"])}
            for lead in db().leads.find().sort("created_at", -1).limit(200)]


@router.post("/leads/{lead_id}/contacted")
def contacted(lead_id: str, role=Depends(user)):
    if not ObjectId.is_valid(lead_id):
        raise HTTPException(404, "Lead not found")
    db().leads.update_one({"_id": ObjectId(lead_id)}, {"$set": {"status": "contacted"}})
    return {"ok": True}


@router.get("/config")
def read_config(role=Depends(tech)):
    return db().agent_configs.find_one({"_id": "main"}, {"_id": 0}) or {}


@router.put("/config")
def save_config(instructions: str = Body(""), brand: str = Body(""), faq: str = Body(""),
                role=Depends(tech)):
    db().agent_configs.update_one({"_id": "main"}, {"$set": {
        "instructions": instructions[:4000], "brand": brand[:4000], "faq": faq[:6000],
        "updated": now()}}, upsert=True)
    return {"ok": True}


@router.get("/health")
def health(role=Depends(tech)):
    try:
        db().command("ping")
        logs = list(db().system_logs.find({}, {"_id": 0}).sort("at", -1).limit(50))
        mongo = True
    except Exception:
        mongo, logs = False, []
    return {"mongodb": mongo, "gemini_key": bool(os.getenv("GEMINI_API_KEY")),
            "lead_webhook": bool(os.getenv("LEAD_WEBHOOK_URL")), "logs": logs}


# ---------- clicks and Shopify orders ----------
@router.post("/click")
def click(ref: str = Body(..., max_length=16), handle: str = Body(..., max_length=200)):
    """Public: the store theme calls this when a customer opens a product from the chat."""
    if not store.allow(f"click:{ref}", 30, 60) or not db().conversations.find_one({"ref": ref}):
        return {"ok": False}
    title = handle
    try:
        con = sqlite3.connect(f"file:{(Path(__file__).parent / 'catalog.db').as_posix()}?mode=ro", uri=True)
        row = con.execute("SELECT title FROM products WHERE product_url LIKE ?", (f"%/products/{handle}",)).fetchone()
        con.close()
        title = row[0] if row else handle
    except sqlite3.Error:
        pass
    db().clicks.insert_one({"ref": ref, "title": title, "at": now()})
    return {"ok": True}


@router.post("/wa-click")
def wa_click(session_id: str = Body(..., max_length=100, embed=True)):
    """Public: the chat widget calls this when a customer opens WhatsApp."""
    ref = ref_of(session_id)
    if not store.allow(f"wa:{ref}", 10, 60) or not db().conversations.find_one({"ref": ref}):
        return {"ok": False}
    db().wa_clicks.insert_one({"ref": ref, "at": now()})
    return {"ok": True}


@router.post("/shopify/order")
async def shopify_order(http: Request):
    """Shopify webhook (order create / cancel). No customer personal details are stored."""
    raw = await http.body()
    secret = os.getenv("SHOPIFY_WEBHOOK_SECRET", "")
    digest = base64.b64encode(hmac.new(secret.encode(), raw, hashlib.sha256).digest())
    if not secret or not hmac.compare_digest(digest, http.headers.get("x-shopify-hmac-sha256", "").encode()):
        raise HTTPException(401, "Bad signature")
    await run_in_threadpool(save_order, json.loads(raw), http.headers.get("x-shopify-topic", ""))
    return {"ok": True}


def save_order(order, topic):
    if topic == "orders/cancelled":
        db().orders.update_one({"_id": str(order["id"])}, {"$set": {"cancelled": True}})
        return
    attrs = {a.get("name"): a.get("value") for a in order.get("note_attributes", [])}
    ref = attrs.get("_kc_ai_assistant") or attrs.get("_kc_ref")  # _kc_ref: carts tagged earlier
    chat = db().conversations.find_one({"ref": ref}) if ref else None
    if not chat or chat["updated"] < now() - timedelta(days=30):  # 30 day window
        return
    suggested = {p["title"] for m in chat["messages"] for p in m["products"]}
    items = [{"title": i["title"], "qty": i["quantity"], "amount": float(i["price"]) * i["quantity"],
              "suggested": i["title"] in suggested} for i in order.get("line_items", [])]
    db().orders.update_one({"_id": str(order["id"])}, {"$setOnInsert": {
        "name": order.get("name"), "session_id": chat["_id"], "items": items, "at": now(),
        "amount": sum(i["amount"] for i in items if i["suggested"]),  # direct: chat showed it
        "paid": float(order.get("total_price") or 0)}}, upsert=True)  # the order total Shopify shows


@router.get("/sales")
def sales(days: int = 30, role=Depends(user)):
    since = now() - timedelta(days=max(1, min(days, 365)))
    query = {"at": {"$gte": since}, "cancelled": {"$ne": True}}
    orders = list(db().orders.find(query).sort("at", -1))
    bought = Counter()
    for o in orders:
        for i in o["items"]:
            bought[i["title"]] += i["qty"]
    for o in orders:
        # everything a chat user bought; orders saved earlier have no "paid", so add up their items
        o["amount"] = o.get("paid") or sum(i["amount"] for i in o["items"])
    return {"orders": len(orders), "revenue": sum(o["amount"] for o in orders),
            "clicks": db().clicks.count_documents({"at": {"$gte": since}}),
            "bought": bought.most_common(10), "recent": orders[:1000]}