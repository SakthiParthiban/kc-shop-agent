# CLAUDE.md — K. Chinnadurai & Co AI Personal Shopper & Concierge (React + FastAPI)

## 1. Project Overview
Build a production-grade AI Shopping & Customer Concierge for **K. Chinnadurai & Co** (`https://kchinnaduraiandco.com`), a 56-year-old heritage silk & ethnic wear brand in Tamil Nadu ("Tharathin Thayagam", Est. 1970).
- **Architecture Goal:** Python FastAPI backend + Modern React (Vite + Tailwind CSS) luxury storefront & floating AI chat concierge widget (ready to embed on Shopify or showcase standalone).

## 2. Locked Tech Stack & Coding Standards
- **Backend Language:** Python 3.10+ (Modular, clean, well-commented).
- **AI SDK & Model:** Official `google-genai` SDK (`from google import genai`, `from google.genai import types`) using **`gemini-3.5-flash-lite`**. NEVER use deprecated `google.generativeai`.
- **Database:** Built-in `sqlite3` (`catalog.db`) — already synced with 397 live Shopify products (`products` table: `id, title, category, tags, price, available, image_url, product_url`).
- **API Server:** `fastapi` + `uvicorn` + `pydantic` (CORS enabled for React frontend).
- **Frontend UI:** **React + Vite + Tailwind CSS + Lucide Icons (`lucide-react`)** — Royal Maroon (`#4A101D` / `#6B1D2F`), Antique Gold (`#C89B3C`), and Warm Ivory (`#FAF6F0`) luxury aesthetic. NO Streamlit, NO plain HTML/CSS files.
- **Security:** Load `GEMINI_API_KEY` from `.env` via `python-dotenv`. Never hardcode secrets.

## 3. Target File Architecture
- `sync_products.py`: (Already built) Syncs live Shopify products into `catalog.db`.
- `knowledge_base.py`: Verified store policies, showroom addresses, and custom tailoring charges.
- `tools.py`: Gemini function-calling tools with docstrings (`search_products`, `get_company_info`, `calculate_tailoring_cost`, `book_video_call_lead`, `get_human_support_options`).
- `agent.py`: Gemini agent (`gemini-3.5-flash-lite`) with tool calling, multi-turn memory, and dynamic follow-up quick-reply chips.
- `api.py`: FastAPI server exposing `POST /api/chat` and `GET /api/health`.
- `frontend/`: React + Vite + Tailwind CSS app featuring a luxury brand preview page and an interactive floating AI Concierge chat widget with 3:4 portrait saree cards, quick-reply chips, and WhatsApp booking links.

## 4. Verified Store Knowledge, Tailoring & Policies
- **Shipping & Returns:** Free shipping across India on orders above ₹1,000; Worldwide shipping available; COD available below ₹5,000 (non-customizable orders only); Easy returns/exchange up to 7 days.
- **Custom Tailoring Rates (Website Options):**
  - Regular Blouse Stitching: ₹500 | Princess Cut Blouse: ₹700 | Padded Option: +₹400
  - Zip & Go Blouse Stitching: +₹300 | One Minute Ready-to-Wear Saree: +₹200 | Fall & Edge: +₹150
  - Cotton Inskirt (7 Part): 95 cm ₹270 | 100 cm ₹290 (Ready-made cotton petticoats: ₹250)
- **Contact & Video Shopping:** Email: `help@kchinnaduraiandco.com` | WhatsApp: `+91 94882 02320` / `+91 73976 52555` | Offers live **Video Call Shopping** (10:00 AM – 8:00 PM IST).
- **Showroom Branches (6 Locations):**
  1. **Eral (1970):** 5/1, Sivan Kovil Keezha Theru, Opp. Eral Bus Stand, Eral – 628801
  2. **Tiruchendur (2016):** 130, North Car Street, Tiruchendur – 628215
  3. **Thoothukudi (2020):** Toovipuram Main Road, Thoothukudi – 628001
  4. **Chennai (2024):** Velachery Main Road, Ramnagar, Palaniappa Nagar, Chennai – 600073
  5. **Tirunelveli (2025):** 9, Thiruvananthapuram Road, Vannarpettai, Tirunelveli – 627003
  6. **Dindigul (2026):** Palani Rd, Opp. KT Super Speciality Hospital, Byepass Junction, Dindigul – 624002

## 5. Strict AI Guardrails
1. **Zero Hallucination:** NEVER invent product names, prices, or links. Only recommend in-stock (`available = 1`) products returned by `search_products()`. Exclude inskirts/petticoats from general `"saree"` searches unless explicitly requested, and sort `price DESC` when `max_price` is given.
2. **Language:** Reply naturally in English, Thanglish, or Tamil matching the customer's language.
3. **Cross-Selling & Escalation:** Suggest matching accessories/inskirts when relevant; for bridal queries, custom orders, or budgets above ₹5,000, proactively recommend **Video Call Shopping** or offer to book a callback via `book_video_call_lead()`.
