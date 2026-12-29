# CLAUDE.md — K. Chinnadurai & Co AI Shopping Concierge (React + FastAPI)

Last checked against the code: 2026-12-28.

## 1. Project Overview
AI shopping and support concierge ("Samantha") for **K. Chinnadurai & Co** (`https://www.kchinnaduraiandco.com`), a heritage silk and ethnic wear brand from Tamil Nadu ("Tharathin Thayagam", Est. 1970). FastAPI backend + React chat widget, deployed on Vercel (`kc-shop-agent-six.vercel.app`) and embedded in the Shopify store through an iframe.

## 2. Working Rules
- **Do not disturb existing features.** Make the smallest change that solves the request, then check with a build.
- Never use the deprecated `google.generativeai`; use `google-genai`.
- Never hardcode secrets. Read them from `.env` / Vercel env variables.
- Frontend is React + Vite + Tailwind v4 + `lucide-react`. No Streamlit (`demo_app.py` is an old demo).
- Current widget colours are the store pink (`#CE0570`, `#D7116A`, `#B00E58`) on warm white. Keep them unless asked.

## 3. Stack and Files
- **AI:** `gemini-3.5-flash-lite`, fallback `gemini-3.6-flash` (`GEMINI_FALLBACK_MODELS`). Photo search also uses `gemini-embedding-2`.
- `api.py`: endpoints `/api/chat`, `/api/chat/image`, `/api/order-status`, `/api/feedback`, `/api/health`; CORS, rate limits, fixed flows for cancel / track / offers.
- `agent.py`: system prompt, tool calling, retries, quick-reply chips.
- `tools.py`: product search, offers, collections, company info, tailoring cost, video call lead, order form, showroom exchange.
- `shopify_live.py`: **live** price and stock from the Shopify Storefront API. Product tools use this.
- `catalog.db` + `sync_products.py` + `visual_search.py`: local catalogue and image embeddings for photo search.
- `orders.py`: read-only order lookup (Admin API). Order number and phone never go to the AI.
- `replies.py`: fixed replies and chips in en, ta, tanglish, hi, te, ml.
- `knowledge_base.py`: verified policies, showrooms, phone numbers. Source of truth for store facts.
- `store.py`: MongoDB sessions, rate limits, leads, feedback; optional lead webhook (n8n).
- `admin.py`: chat logging, admin login, stats, config, click and sales tracking.
- `frontend/src/App.jsx`: chat widget (`?embed` for the iframe, `?embed&page` for the full page).
- `frontend/src/Admin.jsx`: admin panel at `/#admin`.
- `vercel.json`: two services (API + frontend), `frame-ancestors` list for embedding.

## 4. Brand Assets (`frontend/public/`)
- `avatar-face.webp` (256x256): robot picture in chat messages.
- `launcher-face.webp` (512x512): robot picture on the round chat button.
- `logo.ico` (16, 32, 48, 64, 128): round KC logo for the chat header and browser tab.
- The assistant keeps the name **Samantha**.
- `avater.webp`, `image.webp`, `assistant.svg`, `favicon.svg`, `icons.svg` are not used by the widget.

## 5. Env Variables
`GEMINI_API_KEY`, `GEMINI_FALLBACK_MODELS`, `MONGODB_URI`, `LEAD_WEBHOOK_URL`, `DAILY_CAP`, `HOURLY_CAP`, `ADMIN_SECRET`, `ADMIN_PASSWORD`, `TECH_PASSWORD`, `SHOPIFY_DOMAIN`, `SHOPIFY_STOREFRONT_PRIVATE_TOKEN`, `SHOPIFY_ADMIN_TOKEN` (or `SHOPIFY_CLIENT_ID` + `SHOPIFY_CLIENT_SECRET`), `SHOPIFY_ADMIN_API_VERSION`, `SHOPIFY_WEBHOOK_SECRET`, `VS_EXACT_SCORE`, `VS_SIMILAR_SCORE`.

## 6. Store Facts (as in `knowledge_base.py` / `tools.py`)
- Free shipping in India above ₹1,000; worldwide shipping; 5–7 business days.
- COD below ₹5,000, not for customised orders. Website also shows: pay ₹199 now, rest on delivery.
- Exchange within 7 days with bill and tag, folding undisturbed. No exchange for white, stitched or custom items.
- Support: call `+91 94882 02320`, WhatsApp `+91 63841 11286`, `help@kchinnaduraiandco.com`.
- Showrooms (6): Eral, Tiruchendur, Thoothukudi, Chennai, Tirunelveli, Dindigul. 9 AM to 10 PM.
- Zip & Go: ₹800 (our saree) / ₹1,200 (other). One Minute Saree: ₹800 with blouse / ₹600 saree only.
- Gold House: `+91 70944 51476`. The chat gives no live gold rate yet.

## 7. AI Guardrails
1. Never invent product names, prices, links, stock or policies. Recommend only in-stock results from the tools.
2. "saree" search excludes half sarees, frocks and inskirts. With `max_price`, sort highest first.
3. Reply in English by default, or in the customer's language (Tamil, Thanglish etc.).
4. Sell in the chat first, including bridal and high budgets. Offer WhatsApp, phone or Video Call only when the customer asks for a person, has an order, delivery or payment problem, needs bulk or custom work, or the tools cannot answer.
5. "That one" means the product already shown: use `product_details` (exact title only). Ask which one if unclear. Never swap in another product.
6. Show 4 product cards at once; the rest go behind "See more".

## 8. To Confirm With the Store
- Video call hours: the earlier CLAUDE.md said 10:00 AM – 8:00 PM; the booking page plan says 10:30 AM – 6:30 PM.
- Tailoring charges: the earlier CLAUDE.md listed Zip & Go +₹300 and One Minute +₹200; the code uses the values in section 6.