import streamlit as st
from agent import chat_with_agent

st.set_page_config(
    page_title="K. Chinnadurai & Co — AI Personal Shopper",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Force crisp dark text on warm ivory/white cards even when browser is in Dark Mode
st.markdown(
    """
    <style>
    @import url('https://googleapis.com');

    .stApp {
        background-color: #FAF6F0 !important;
        font-family: 'Plus Jakarta Sans', sans-serif;
        color: #2C1A1D !important;
    }
    section[data-testid="stSidebar"] {
        background-color: #4A101D !important;
        border-right: 2px solid #C89B3C;
    }
    section[data-testid="stSidebar"] * {
        color: #FAF6F0 !important;
    }
    section[data-testid="stSidebar"] .stButton > button {
        background-color: #6B1D2F !important;
        border: 1px solid #C89B3C !important;
        color: #FAF6F0 !important;
        border-radius: 8px;
        text-align: left;
        font-size: 0.88rem;
    }
    section[data-testid="stSidebar"] .stButton > button:hover {
        background-color: #C89B3C !important;
        color: #2C1A1D !important;
        font-weight: 600;
    }
    .sidebar-brand {
        background: linear-gradient(135deg, #6B1D2F, #3A0A15);
        border: 1.5px solid #C89B3C;
        border-radius: 10px;
        padding: 14px;
        text-align: center;
        margin-bottom: 14px;
    }
    .sidebar-brand h2 {
        font-family: 'Playfair Display', Georgia, serif;
        color: #F8E7C1 !important;
        font-size: 1.2rem;
        margin: 0;
    }
    .sidebar-brand p {
        color: #D4AF37 !important;
        font-size: 0.78rem;
        margin: 4px 0 0 0;
        letter-spacing: 0.6px;
    }
    .top-strip {
        background: linear-gradient(90deg, #4A101D 0%, #6B1D2F 50%, #4A101D 100%);
        color: #F8E7C1 !important;
        text-align: center;
        padding: 8px 12px;
        font-size: 0.84rem;
        border-radius: 8px;
        border: 1px solid #C89B3C;
        margin-bottom: 14px;
    }
    .brand-header {
        background-color: #FFFFFF !important;
        border: 1.5px solid #E5D3B3;
        border-top: 4px solid #6B1D2F;
        border-radius: 12px;
        padding: 18px 24px;
        margin-bottom: 18px;
        box-shadow: 0 4px 14px rgba(74, 16, 29, 0.06);
    }
    .brand-title {
        font-family: 'Playfair Display', Georgia, serif;
        color: #6B1D2F !important;
        font-size: 1.75rem;
        font-weight: 700;
        margin: 0;
    }
    .brand-subtitle {
        color: #5C4033 !important;
        font-size: 0.92rem;
        margin: 4px 0 0 0;
    }
    .gold-star { color: #C89B3C !important; }

    /* Force dark readable text inside all chat bubbles & markdown */
    div[data-testid="stChatMessage"] {
        background-color: #FFFFFF !important;
        border: 1px solid #E5D3B3 !important;
        border-radius: 12px;
        padding: 14px 18px;
        margin-bottom: 12px;
    }
    div[data-testid="stChatMessage"] p,
    div[data-testid="stChatMessage"] li,
    div[data-testid="stChatMessage"] span,
    div[data-testid="stChatMessage"] strong,
    div[data-testid="stChatMessage"] em {
        color: #2C1A1D !important;
    }

    .product-title {
        font-size: 0.9rem;
        font-weight: 600;
        color: #2C1A1D !important;
        margin: 8px 0 4px 0;
        line-height: 1.35;
        min-height: 2.7em;
    }
    .product-price {
        font-size: 1.08rem;
        font-weight: 700;
        color: #6B1D2F !important;
        margin-bottom: 8px;
    }
    a[data-testid="stBaseLinkButton-secondary"] {
        background-color: #6B1D2F !important;
        color: #FFFFFF !important;
        border: 1px solid #C89B3C !important;
        border-radius: 6px !important;
        font-weight: 600 !important;
    }
    a[data-testid="stBaseLinkButton-secondary"] p {
        color: #FFFFFF !important;
    }
    a[data-testid="stBaseLinkButton-secondary"]:hover {
        background-color: #C89B3C !important;
    }
    a[data-testid="stBaseLinkButton-secondary"]:hover p {
        color: #2C1A1D !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "Vanakkam! Welcome to **K. Chinnadurai & Co** (*Tharathin Thayagam* — Est. 1970). ✦\n\n"
                "Ungalukku enna budget-la, enna type saree (Silk, Banarasi, Cotton, Half Saree) venum nu sollunga—or showroom & delivery details kelunga!"
            ),
            "products": [],
        }
    ]

if "agent_history" not in st.session_state:
    st.session_state.agent_history = []

if "queued_prompt" not in st.session_state:
    st.session_state.queued_prompt = None


def render_product_cards(products: list[dict]) -> None:
    if not products:
        return
    st.markdown(
        '<p style="color:#6B1D2F !important; font-weight:700; margin:12px 0 8px 0; font-size:1rem;">✦ Curated Styles For You</p>',
        unsafe_allow_html=True,
    )
    for row_start in range(0, len(products), 3):
        row_items = products[row_start : row_start + 3]
        cols = st.columns(3)
        for idx, product in enumerate(row_items):
            with cols[idx]:
                with st.container(border=True):
                    img_url = product.get("image_url", "")
                    if img_url:
                        st.image(img_url, use_container_width=True)
                    raw_title = product.get("title", "Saree")
                    short_title = raw_title[:65] + "..." if len(raw_title) > 68 else raw_title
                    price = product.get("price", 0)
                    buy_url = product.get("product_url", "https://kchinnaduraiandco.com")
                    st.markdown(
                        f'<div class="product-title">{short_title}</div>'
                        f'<div class="product-price">₹{price:,.0f}</div>',
                        unsafe_allow_html=True,
                    )
                    st.link_button("View & Buy ↗", buy_url, use_container_width=True)


with st.sidebar:
    st.markdown(
        """
        <div class="sidebar-brand">
            <h2>✦ K. CHINNADURAI & CO ✦</h2>
            <p>THARATHIN THAYAGAM • EST. 1970</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("### ✦ Store Highlights")
    st.markdown(
        """
        - **Free Shipping** across India above ₹1,000
        - **Cash on Delivery** below ₹5,000
        - **7-Day** Easy Returns & Exchange
        - **Live Video Call** Saree Shopping
        - **6 Showrooms:** Eral, Tiruchendur, Thoothukudi, Chennai, Tirunelveli & Dindigul
        """
    )
    st.divider()
    st.markdown("### ✦ Try Asking")
    sample_prompts = [
        "1500 budget la silk saree kaattu",
        "Banarasi silk saree under ₹1,300",
        "Tiruchendur & Chennai showroom address?",
        "6000 budget bridal silk saree venum",
        "COD and shipping rules enna?",
    ]
    for prompt_text in sample_prompts:
        if st.button(prompt_text, use_container_width=True):
            st.session_state.queued_prompt = prompt_text

    st.divider()
    if st.button("🗑️ Clear Conversation", use_container_width=True):
        st.session_state.messages = [st.session_state.messages[0]]
        st.session_state.agent_history = []
        st.rerun()

st.markdown(
    """
    <div class="top-strip">
        ✦ Free Shipping Across India Above ₹1,000 &nbsp;|&nbsp; COD Available Below ₹5,000 &nbsp;|&nbsp; Trusted Since 1970 ✦
    </div>
    <div class="brand-header">
        <h1 class="brand-title"><span class="gold-star">✦</span> K. Chinnadurai & Co — AI Personal Shopper</h1>
        <p class="brand-subtitle">Tharathin Thayagam • Ask in English or Thanglish for live sarees, prices & showroom help</p>
    </div>
    """,
    unsafe_allow_html=True,
)

for msg in st.session_state.messages:
    avatar = "🛍️" if msg["role"] == "assistant" else "🧑"
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])
        if msg["role"] == "assistant" and msg.get("products"):
            render_product_cards(msg["products"])

user_input = st.chat_input("Ask about sarees, budget (e.g., 1500 silk saree), or stores...")
if st.session_state.queued_prompt:
    user_input = st.session_state.queued_prompt
    st.session_state.queued_prompt = None

if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user", avatar="🧑"):
        st.markdown(user_input)

    with st.chat_message("assistant", avatar="🛍️"):
        with st.spinner("Searching our collections..."):
            reply_text, products, updated_history = chat_with_agent(
                user_input, st.session_state.agent_history
            )
            st.session_state.agent_history = updated_history
            st.markdown(reply_text)
            if products:
                render_product_cards(products)

    st.session_state.messages.append(
        {"role": "assistant", "content": reply_text, "products": products}
    )
