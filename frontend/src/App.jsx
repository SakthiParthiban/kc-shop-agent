import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import {
  ArrowUpRight, CheckCheck, ChevronLeft, ChevronRight, ExternalLink, Headset, ImagePlus, Minus, Package,
  ShieldCheck, Sparkle, Store, Tag, Truck, User, X, ThumbsDown, ThumbsUp, RotateCcw,
  MessageCircle, Phone,
} from 'lucide-react'

const API_URL = import.meta.env.DEV ? 'http://localhost:8000/api/chat' : '/api/chat'
const ORDER_URL = API_URL.replace(/chat$/, 'order-status')
const trackWhatsApp = (session) => fetch(API_URL.replace(/chat$/, 'admin/wa-click'), {
  method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ session_id: session }),
}).catch(() => {})

const EMBED = new URLSearchParams(window.location.search).has('embed')
const PAGE = EMBED && new URLSearchParams(window.location.search).has('page') // dedicated page: always open, fills the page
const LINK_TARGET = EMBED ? '_top' : '_blank' // store pages open in the same tab
const LOGO = '/logo.ico' // copy of the theme's favicon, in frontend/public
const SAVE_KEY = 'kc-chat-v2' // new key: drops chats saved with the old flow

function loadSaved() {
  try {
    const data = JSON.parse(localStorage.getItem(SAVE_KEY))
    return data && Date.now() - data.at < 24 * 60 * 60 * 1000 ? data : null
  } catch {
    return null
  }
}

// Tells the store page this shopper used the chat, so a later order can be counted (30 days).
// Same code as ref_of() in admin.py: the real session id never leaves the chat.
async function shareRef(session) {
  if (!EMBED) return
  try {
    const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(session))
    const ref = Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, '0')).join('').slice(0, 16)
    window.parent.postMessage({ type: 'kc-ref', ref }, '*')
  } catch { /* old browser: product links still carry kc_ref */ }
}

// Phone photos are often 4-8 MB, so shrink before uploading.
async function compressImage(file, maxSide = 1280) {
  const bitmap = await createImageBitmap(file)
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(bitmap.width * scale)
  canvas.height = Math.round(bitmap.height * scale)
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#fff'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('compress'))), 'image/jpeg', 0.85))
}

// Samantha's robot picture, in frontend/public: square, safe inside a round mask.
const AVATAR_SRC = '/avatar-face.webp' // chat avatar
const LAUNCHER_SRC = '/launcher-face.webp' // round chat button
const LAUNCHER_SIZE = 60 // px
const TEASER_SIZE = { width: 220, height: 132 } // px the page gives the closed chat, so the bubble fits
const TEASER_KEY = 'kc-teaser-off'

const VIDEO_CALL_URL = 'https://www.kchinnaduraiandco.com/pages/shop-by-video-call'
// The full-size chat page on the website (the arrow next to Minimize). Local theme preview while developing.
const CHAT_PAGE_URL = import.meta.env.DEV
  ? 'http://127.0.0.1:9292/pages/customer-support?view=ai-assistant'
  : 'https://www.kchinnaduraiandco.com/pages/customer-support?view=ai-assistant'

const QUICK_LINKS = [
  { label: 'Browse Collections', icon: DressIcon, message: 'Show me your collections', action: 'collections' },
  { label: 'Shipping Info', icon: Truck, message: 'What are the shipping and COD rules?', action: 'shipping' },
  { label: 'Offers & Deals', icon: Tag, message: 'Show me current offers and deals', action: 'offers' },
  { label: 'Video Call Shopping', icon: Headset, url: VIDEO_CALL_URL },
  { label: 'Search by Photo', icon: ImagePlus, action: 'photo' },
  { label: 'Our Showrooms', icon: Store, message: 'Show me your showrooms', action: 'stores' },
  { label: 'Track My Order', icon: Package, message: 'Track my order', action: 'track'},
  { label: 'Return & Exchange', icon: RotateCcw, message: 'What is the return and exchange policy?' },
]

const now = () => new Date().toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
const newSessionId = () => `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
// Shown one by one when the chat is opened for the first time.
const INTRO = [
  { id: 'welcome', role: 'bot', text: "Hello! 👋 I’m Samantha. Welcome to K. Chinnadurai & Co." },
  { id: 'ask-lang', role: 'bot', text: 'Which language do you prefer?', askLang: true },
]
const LANGUAGES = [
  { code: 'en', label: 'English', ready: 'Great! How can I help you today?' },
  { code: 'ta', label: 'தமிழ்', ready: 'சரி! இன்று நான் எப்படி உதவலாம்?' },
  { code: 'tanglish', label: 'Thanglish', ready: 'Super! Sollunga, enna paakkareenga?' },
  { code: 'hi', label: 'हिन्दी', ready: 'ठीक है! आज मैं आपकी कैसे मदद करूँ?' },
  { code: 'te', label: 'తెలుగు', ready: 'సరే! ఈరోజు మీకు ఎలా సహాయం చేయగలను?' },
  { code: 'ml', label: 'മലയാളം', ready: 'ശരി! ഇന്ന് ഞാൻ എങ്ങനെ സഹായിക്കണം?' },
]
const MAIN_LANGUAGES = LANGUAGES.filter((l) => l.code === 'en' || l.code === 'ta')
const OTHER_LANGUAGES = LANGUAGES.filter((l) => l.code !== 'en' && l.code !== 'ta')
const LANG_BUTTON = 'cursor-pointer rounded-md border border-[#D7116A] bg-white px-3 py-1.5 text-xs font-semibold text-[#B00E58] hover:bg-[#F5F4F0]'

// Quick link labels. Only English and Tamil are translated; other languages show English.
// First item is the heading, then the labels in QUICK_LINKS order.
const LABELS = {
  en: ['Quick Links', 'Browse Collections', 'Shipping Info', 'Offers & Deals', 'Video Call Shopping', 'Search by Photo', 'Our Showrooms', 'Track My Order', 'Return & Exchange'],
  ta: ['விரைவு இணைப்புகள்', 'கலெக்ஷன்கள்', 'டெலிவரி விவரம்', 'சலுகைகள்', 'வீடியோ கால் ஷாப்பிங்', 'போட்டோ தேடல்', 'ஷோரூம்கள்', 'ஆர்டர் நிலை', 'ரிட்டர்ன் & எக்ஸ்சேஞ்ச்'],
}

const isWebUrl = (url) => /^https?:\/\//i.test(url || '')

const SUPPORT_WHATSAPP = '6384111286' // every other number opens the dialer

// A phone number or WhatsApp link shown as a tap-to-call / tap-to-chat button.
// A phone number or WhatsApp link shown as a pink underlined link.
function ContactButton({ href, whatsapp, children }) {
  return (
    <a href={href} target={whatsapp ? '_blank' : undefined} rel="noopener noreferrer"
      className="font-semibold whitespace-nowrap text-[#CE0570] underline">
      {children}
    </a>
  )
}

/* Turns **bold**, links and phone numbers in the bot reply into real elements (no raw HTML). */
function RichText({ text }) {
  return text.split(/(\*\*[^*]+\*\*|https?:\/\/[^\s)]+|(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b)/g).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={i}><RichText text={part.slice(2, -2)} /></strong>
    if (part.startsWith('https://wa.me/')) return <ContactButton key={i} href={part} whatsapp>WhatsApp us</ContactButton>
    if (isWebUrl(part)) {
      return (
        <a key={i} href={part} target="_blank" rel="noopener noreferrer"
          className="font-semibold break-all text-[#CE0570] underline">
          {part}
        </a>
      )
    }
    if (/^(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}$/.test(part)) {
      const number = part.replace(/\D/g, '').slice(-10)
      const whatsapp = number === SUPPORT_WHATSAPP
      return (
        <ContactButton key={i} whatsapp={whatsapp}
          href={whatsapp ? `https://wa.me/91${number}` : `tel:+91${number}`}>
          {number.slice(0, 5)} {number.slice(5)}
        </ContactButton>
      )
    }
    return part
  })
}

function DressIcon({ className }) {
  return (
    <svg viewBox="0 0 24 24" className={`${className} fill-current`} aria-hidden="true">
      <path d="M8 2h1.5l.3 2.2L12 5.5l2.2-1.3.3-2.2H16l-.3 4-1.4 3.6L19 21q-7 2.500-14 0L9.700 9.600 8.300 6z" />
    </svg>
  )
}

/* Sideways list with arrow buttons instead of a scrollbar. */
function Carousel({ children }) {
  const box = useRef(null)
  const [edge, setEdge] = useState({ left: false, right: false })

  useEffect(() => {
    const el = box.current
    if (!el) return
    const update = () => setEdge({
      left: el.scrollLeft > 4,
      right: el.scrollLeft + el.clientWidth < el.scrollWidth - 4,
    })
    update()
    el.addEventListener('scroll', update, { passive: true })
    const watcher = new ResizeObserver(update)
    watcher.observe(el)
    return () => { el.removeEventListener('scroll', update); watcher.disconnect() }
  }, [children])

  const go = (direction) => box.current?.scrollBy({ left: direction * box.current.clientWidth * 0.8, behavior: 'smooth' })
  const arrow = 'absolute top-[38%] z-[1] grid size-7 -translate-y-1/2 cursor-pointer place-items-center rounded-full border border-[#DCDBD5] bg-white text-[#B00E58] shadow-md hover:bg-[#F5F4F0]'
  return (
    <div className="relative ml-[52px]">
      <div ref={box} className="flex snap-x gap-2 overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {children}
      </div>
      {edge.left && <button type="button" aria-label="Previous" onClick={() => go(-1)} className={`${arrow} -left-3`}><ChevronLeft className="size-4" /></button>}
      {edge.right && <button type="button" aria-label="Next" onClick={() => go(1)} className={`${arrow} -right-2`}><ChevronRight className="size-4" /></button>}
    </div>
  )
}

function BotAvatar() {
  return (
    <div className="relative size-10 shrink-0">
      <img src={AVATAR_SRC} alt="" className="size-10 rounded-full border border-[#DCDBD5] object-cover" />
      <span className="absolute right-0 bottom-0 size-2.5 rounded-full border-2 border-white bg-[#4CB528]" />
    </div>
  )
}

/* Simple gopuram silhouette for the header background. */
function TempleOverlay() {
  const tower = (x, base, width, tiers) => (
    <g key={x}>
      {Array.from({ length: tiers }, (_, i) => {
        const w = width - i * (width / (tiers + 1.5))
        const y = base - (i + 1) * 9
        return (
          <g key={i}>
            <rect x={x - w / 2} y={y + 3} width={w} height="6" />
            <rect x={x - w / 2 - 3} y={y} width={w + 6} height="2.5" rx="1" />
            {[-0.35, 0, 0.35].map((o) => <circle key={o} cx={x + w * o} cy={y - 1} r="2" />)}
          </g>
        )
      })}
      <path d={`M${x - 8} ${base - tiers * 9}q8 -14 16 0z`} />
      <rect x={x - 0.75} y={base - tiers * 9 - 15} width="1.5" height="9" />
    </g>
  )
  return (
    <svg viewBox="0 0 170 74" className="pointer-events-none absolute right-0 bottom-0 h-full w-[170px] fill-[#FF9DBB] opacity-20" aria-hidden="true">
      {tower(92, 74, 58, 6)}
      {tower(42, 74, 36, 4)}
      {tower(143, 74, 42, 4)}
    </svg>
  )
}

function ProductCard({ product, onView }) {
  const off = product.compare_at_price > product.price
    ? Math.round((1 - product.price / product.compare_at_price) * 100) : 0
  return (
    <article className="flex w-36 shrink-0 snap-start flex-col overflow-hidden rounded-xl border border-[#DCDBD5] bg-white">
      <div className="relative aspect-[3/4] w-full shrink-0 overflow-hidden bg-[#EFEEE9]">
        {isWebUrl(product.image_url) && (isWebUrl(product.product_url) ? (
          <a href={product.product_url} target={LINK_TARGET} rel="noopener noreferrer" onClick={onView} className="absolute inset-0">
            <img src={product.image_url} alt={product.title} loading="lazy" className="size-full object-cover" />
          </a>
        ) : (
          <img src={product.image_url} alt={product.title} loading="lazy" className="absolute inset-0 size-full object-cover" />
        ))}
      </div>
      <div className="flex flex-1 flex-col gap-1 p-2">
        <h3 className="line-clamp-2 min-h-[33px] text-xs leading-snug text-[#2E1F1F]" title={product.title}>{product.title}</h3>
        <p className="text-sm font-bold text-[#A80852]">₹{Number(product.price).toLocaleString('en-IN')}</p>
        <div className="h-[17px]">
          {off > 0 && (
            <p className="text-[11px]">
              <s className="text-[#8F6B78]">₹{Number(product.compare_at_price).toLocaleString('en-IN')}</s>
              <span className="ml-1 font-bold text-[#1E7A2C]">{off}% off</span>
            </p>
          )}
        </div>
        {isWebUrl(product.product_url) && (
          <a href={product.product_url} target={LINK_TARGET} rel="noopener noreferrer" onClick={onView}
            className="flex items-center justify-center gap-1 rounded-md bg-[#1A7A3C] py-1.5 text-[10px] font-bold text-white uppercase hover:bg-[#135C2D]">
            View &amp; Buy <ArrowUpRight className="size-3.5" />
          </a>
        )}
      </div>
    </article>
  )
}

function CollectionLinks({ collections }) {
  return (
    <div className="ml-[52px] grid grid-cols-2 gap-1.5">
      {collections.map((c) => (
        <a key={c.url} href={c.url} target={LINK_TARGET} rel="noopener noreferrer"
          className="flex items-center justify-between gap-1 rounded-md border border-[#DCDBD5] bg-white px-2.5 py-2 text-[11px] font-medium text-[#2E1F1F] hover:border-[#D7116A]">
          {c.title}
          <ChevronRight className="size-3.5 shrink-0 text-[#B00E58]" />
        </a>
      ))}
    </div>
  )
}

/* Photo and name open the branch page; buttons open Maps or the dialer. */
function StoreCard({ store }) {
  return (
    <article className="flex w-52 shrink-0 snap-start flex-col overflow-hidden rounded-xl border border-[#DCDBD5] bg-white">
      <a href={store.page_url} target={LINK_TARGET} rel="noopener noreferrer" className="block">
        <img src={store.image_url} alt={`${store.city} showroom`} loading="lazy"
          className="aspect-[16/10] w-full bg-[#EFEEE9] object-cover" />
        <h3 className="px-2 pt-2 text-sm font-bold text-[#CE0570]">{store.city} ({store.opened})</h3>
      </a>
      <p className="flex-1 px-2 pt-1 text-[11px] leading-snug text-[#5C3A48]">{store.address}</p>
      <div className="flex gap-1.5 p-2">
        <a href={store.directions_url} target="_blank" rel="noopener noreferrer"
          className="flex-1 rounded-md bg-[#D7116A] py-1.5 text-center text-xs font-semibold text-white hover:bg-[#A80852]">
          Directions
        </a>
        <a href={`tel:${store.phone}`}
          className="rounded-md border border-[#DCDBD5] px-3 py-1.5 text-xs font-semibold text-[#B00E58]">
          Call
        </a>
      </div>
    </article>
  )
}

function QuickLinks({ onSelect, disabled, lang }) {
  const [heading, ...labels] = LABELS[lang] ?? LABELS.en
  return (
    <section className="ml-0 sm:ml-9 rounded-2xl border border-[#DCDBD5] bg-[#F5F4F0] p-2">
      <h2 className="mb-2 flex items-center gap-2 px-1 text-sm font-bold text-[#B00E58]">
        <Sparkle className="size-3.5 fill-current" /> {heading}
      </h2>
      <div className="grid grid-cols-2 gap-1.5">
        {QUICK_LINKS.map(({ label, icon: Icon, message, action, url, wide }, i) => (
          <button key={label} type="button" disabled={disabled} onClick={() => (url ? window.open(url, LINK_TARGET) : onSelect(lang === 'ta' ? labels[i] : message, action))}
            className={`${wide ? 'col-span-2 ' : ''}flex min-h-[34px] min-w-0 cursor-pointer items-center gap-1.5 rounded-md border border-[#DCDBD5] bg-[#FFFFFF] pr-1 pl-2 text-left text-[#2E1F1F] transition hover:border-[#D7116A] hover:bg-white disabled:opacity-50`}>
            <Icon className="size-4 shrink-0 text-[#D7116A]" strokeWidth={2.2} />
            <span className="min-w-0 flex-1 text-[10.5px] leading-tight font-medium tracking-tight">{labels[i] ?? label}</span>
            <ChevronRight className="size-3.5 shrink-0 text-[#B00E58]" />
          </button>
        ))}
      </div>
    </section>
  )
}


// Return / exchange steps, shown only after the order is found.
// The customer's optional reason goes into the WhatsApp message; it is not saved.
const RETURN_PHONE = '+91 63841 11286'
const RETURN_WHATSAPP = '916384111286'
const ACCOUNT_URL = 'https://www.kchinnaduraiandco.com/account'
const RETURN_TEXT = {
  en: {
    reason: 'Reason (optional)', chat: 'Message our team on WhatsApp',
    return: `Sorry for the trouble. We found your order. To submit a return request:
${ACCOUNT_URL}

1. Enter the email address you used to place the order.
2. Enter the 6-digit verification code sent to that email. No password needed.
3. Open the order you want to return.
4. Choose Return items / Request return.
5. Select the product(s) and quantity, then add the reason and any note.
6. Click Request return to submit.

You will get a confirmation email. Our team will review it and tell you the approval and next steps. Please do not send the product before you get approval or instructions.
If you cannot see your order or the return option, contact us on WhatsApp ${RETURN_PHONE}.`,
    exchange: `Sorry for the trouble. We found your order. For an exchange, contact our team on WhatsApp ${RETURN_PHONE} with your order number. The team will confirm the available options and next steps.`,
    rule: 'Exchange is within 7 days, with the bill and tag, saree folding undisturbed. White items and stitched or custom-made items cannot be exchanged.',
  },
  ta: {
    reason: 'காரணம் (விருப்பம்)', chat: 'WhatsApp-ல் எங்கள் குழுவுக்கு அனுப்புங்கள்',
    return: `சிரமத்திற்கு மன்னிக்கவும். உங்கள் ஆர்டர் கிடைத்துவிட்டது. ரிட்டர்ன் கோரிக்கை அனுப்ப:
${ACCOUNT_URL}

1. ஆர்டர் செய்தபோது கொடுத்த email address-ஐ உள்ளிடுங்கள்.
2. அந்த email-க்கு வரும் 6 இலக்க verification code-ஐ உள்ளிட்டு login செய்யுங்கள். Password தேவையில்லை.
3. ரிட்டர்ன் செய்ய வேண்டிய ஆர்டரைத் திறங்கள்.
4. Return items / Request return என்பதைத் தேர்வு செய்யுங்கள்.
5. பொருள், எண்ணிக்கையைத் தேர்வு செய்து, காரணம் மற்றும் தேவையான குறிப்பை எழுதுங்கள்.
6. Request return-ஐ அழுத்தி submit செய்யுங்கள்.

கோரிக்கை வந்ததும் confirmation email வரும். எங்கள் குழு பார்த்து approval மற்றும் அடுத்த படிகளைத் தெரிவிப்பார்கள். Approval அல்லது instructions வருவதற்கு முன் பொருளை அனுப்ப வேண்டாம்.
ஆர்டர் அல்லது return option தெரியவில்லை என்றால் WhatsApp ${RETURN_PHONE}-ல் தொடர்பு கொள்ளுங்கள்.`,
    exchange: `சிரமத்திற்கு மன்னிக்கவும். உங்கள் ஆர்டர் கிடைத்துவிட்டது. எக்ஸ்சேஞ்ச் செய்ய, உங்கள் ஆர்டர் எண்ணுடன் WhatsApp ${RETURN_PHONE}-ல் எங்கள் குழுவைத் தொடர்பு கொள்ளுங்கள். கிடைக்கும் options மற்றும் அடுத்த படிகளைக் குழு உறுதி செய்வார்கள்.`,
    rule: '7 நாட்களுக்குள், பில் மற்றும் டேக் உடன், சேலை மடிப்பு கலையாமல் எக்ஸ்சேஞ்ச் செய்யலாம். வெள்ளை நிறப் பொருட்கள், தைத்த அல்லது கஸ்டம் பொருட்கள் மாற்ற முடியாது.',
  },
  tanglish: {
    reason: 'Reason (optional)', chat: 'Team-ku WhatsApp pannunga',
    return: `Sorry for the trouble. Unga order kidaichiruchu. Return request submit panna:
${ACCOUNT_URL}

1. Order place pannumbodhu use panna email address enter pannunga.
2. Andha email-ku varra 6-digit verification code enter panni login pannunga. Password thevai illa.
3. Return panna vendiya order-ai open pannunga.
4. Return items / Request return option-ai select pannunga.
5. Return panna vendiya product(s), quantity select panni, reason and thevaiyana note kudunga.
6. Request return click panni submit pannunga.

Request vandhadhum confirmation email varum. Enga team review panni approval and next steps therivippaanga. Approval/instructions varradhukku munnaadi product-ai anuppa vendaam.
Order illa return option theriyalana, WhatsApp ${RETURN_PHONE}-la contact pannunga.`,
    exchange: `Sorry for the trouble. Unga order kidaichiruchu. Exchange venumna, unga order number-oda WhatsApp ${RETURN_PHONE}-la team-ai contact pannunga. Team available options and next steps confirm pannuvaanga.`,
    rule: '7 days-kulla, bill and tag-oda, saree folding kalaiyaama exchange pannalaam. White items, stitched illa custom-made items exchange panna mudiyaadhu.',
  },
}
const DETAIL_TEXT = {
  en: { date: 'Ordered on', total: 'Order total' },
  ta: { date: 'ஆர்டர் செய்த தேதி', total: 'மொத்தத் தொகை' },
  tanglish: { date: 'Order panna date', total: 'Order total' },
}
const day = (d) => new Date(d).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
const rupees = (n) => `₹${Number(n).toLocaleString('en-IN')}`

// Order form for tracking, details, return and exchange. The order number goes straight to /api/order-status
// (not to the AI chat) and are never saved in the browser.
const TRACK_TEXT = {
  en: { order: 'Type order number (e.g. 1234)', label: 'Enter your order number', hint: 'You can find it in the order confirmation email or WhatsApp message you received.', go: 'Check status', busy: 'Checking...',
        missing: 'Please enter your order number.',
        notFound: 'I could not match these details. Please check the order number in your confirmation email or WhatsApp, or call +91 94882 02320 or WhatsApp +91 63841 11286.',
        limited: 'Too many tries. Please wait a little, or call +91 94882 02320 or WhatsApp +91 63841 11286.',
        down: 'Order status is not available right now. Please call +91 94882 02320 or WhatsApp +91 63841 11286.',
        steps: ['Confirmed', 'Shipped', 'Out for delivery', 'Delivered'],
        stages: { cancelled: 'This order is cancelled.', returned: 'This order was returned.', partial: 'Part of your order has shipped.', placed: 'Your order is confirmed and being prepared.', shipped: 'Your order has shipped.', out_for_delivery: 'Your order is out for delivery.', delivered: 'Your order was delivered.' },
        payment: 'Payment', track: 'Track parcel', est: 'Expected delivery', again: 'Check another order' },
  ta: { order: 'ஆர்டர் எண் (எ.கா. 1234)', label: 'உங்கள் ஆர்டர் எண்ணை உள்ளிடுங்கள்', hint: 'உங்களுக்கு வந்த ஆர்டர் உறுதிப்படுத்தல் email அல்லது WhatsApp மெசேஜில் ஆர்டர் எண் இருக்கும்.', go: 'நிலை பார்க்க', busy: 'பார்க்கிறேன்...',
        missing: 'உங்கள் ஆர்டர் எண்ணை உள்ளிடுங்கள்.',
        notFound: 'இந்த விவரங்கள் பொருந்தவில்லை. உங்கள் confirmation email அல்லது WhatsApp-ல் உள்ள ஆர்டர் எண்ணைச் சரிபார்க்கவும், அல்லது call +91 94882 02320 / WhatsApp +91 63841 11286.',
        limited: 'அதிக முயற்சிகள். சிறிது நேரம் கழித்து முயலவும், அல்லது call +91 94882 02320 / WhatsApp +91 63841 11286.',
        down: 'ஆர்டர் நிலை இப்போது கிடைக்கவில்லை. call +91 94882 02320 / WhatsApp +91 63841 11286.',
        steps: ['உறுதி', 'அனுப்பப்பட்டது', 'டெலிவரிக்கு வெளியே', 'டெலிவரி ஆனது'],
        stages: { cancelled: 'இந்த ஆர்டர் ரத்து செய்யப்பட்டது.', returned: 'இந்த ஆர்டர் திரும்பப் பெறப்பட்டது.', partial: 'உங்கள் ஆர்டரின் ஒரு பகுதி அனுப்பப்பட்டது.', placed: 'உங்கள் ஆர்டர் உறுதியாகி தயாராகிறது.', shipped: 'உங்கள் ஆர்டர் அனுப்பப்பட்டது.', out_for_delivery: 'உங்கள் ஆர்டர் டெலிவரிக்கு வந்துகொண்டிருக்கிறது.', delivered: 'உங்கள் ஆர்டர் டெலிவரி ஆனது.' },
        payment: 'பணம்', track: 'பார்சல் டிராக் செய்ய', est: 'எதிர்பார்க்கும் டெலிவரி', again: 'வேறு ஆர்டர் பார்க்க' },
  tanglish: { order: 'Order number type pannunga (e.g. 1234)', label: 'Unga order number kudunga', hint: 'Ungalukku vandha order confirmation email illa WhatsApp message-la order number irukkum.', go: 'Status paaru', busy: 'Paakkuren...',
        missing: 'Unga order number kudunga.',
        notFound: 'Indha details match aagala. Confirmation email illa WhatsApp-la irukka order number-ah check pannunga, illa call +91 94882 02320 / WhatsApp +91 63841 11286.',
        limited: 'Neraya muraiyi try pannitteenga. Konjam neram kazhichu try pannunga, illa call +91 94882 02320 / WhatsApp +91 63841 11286.',
        down: 'Order status ippo kedaikkala. call +91 94882 02320 illa WhatsApp +91 63841 11286.',
        steps: ['Confirmed', 'Shipped', 'Out for delivery', 'Delivered'],
        stages: { cancelled: 'Indha order cancel aagiduchu.', returned: 'Indha order return aagiduchu.', partial: 'Unga order-la oru paguthi anuppiyaachu.', placed: 'Unga order confirm aagi ready aagittu irukku.', shipped: 'Unga order anuppiyaachu.', out_for_delivery: 'Unga order delivery-ku vandhuttu irukku.', delivered: 'Unga order delivery aagiduchu.' },
        payment: 'Payment', track: 'Parcel track pannunga', est: 'Expected delivery', again: 'Innoru order paaru' },
}
const STAGE_STEP = { placed: 0, partial: 1, shipped: 1, out_for_delivery: 2, delivered: 3 }

let chatSession = '' // the order form tells the server which chat it belongs to

// `saved` (admin only) is a past check, shown the way the customer saw it.
function OrderTrack({ lang, purpose = 'track', saved }) {
  const t = TRACK_TEXT[lang] ?? TRACK_TEXT.en
  const rt = RETURN_TEXT[lang] ?? RETURN_TEXT.en
  const dt = DETAIL_TEXT[lang] ?? DETAIL_TEXT.en
  const isReturn = purpose === 'return' || purpose === 'exchange'
  const [reason, setReason] = useState('')
  const [order, setOrder] = useState('')
  const [state, setState] = useState({
    busy: false, result: saved?.order ?? null,
    error: !saved || saved.status === 'ok' ? '' : saved.status === 'not_found' ? t.notFound : t.down,
  })

  async function submit(e) {
    e.preventDefault()
    if (state.busy) return
    if (!order.replace(/\D/g, '')) return setState({ busy: false, error: t.missing, result: null })
    setState({ busy: true, error: '', result: null })
    try {
      const res = await fetch(ORDER_URL, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ order_number: order, session_id: chatSession, lang }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      if (data.status === 'ok') setState({ busy: false, error: '', result: data.order })
      else setState({ busy: false, result: null, error: data.status === 'not_found' ? t.notFound : data.status === 'limited' ? t.limited : t.down })
    } catch {
      setState({ busy: false, result: null, error: t.down })
    }
  }

  const r = state.result
  const field = 'w-full min-w-0 rounded-md border border-[#DCDBD5] bg-white px-3 py-2 text-sm text-[#2E1F1F] outline-none focus:border-[#D7116A]'
  if (r && isReturn && r.stage !== 'cancelled' && r.stage !== 'returned') {
    const note = `${purpose === 'return' ? 'Return' : 'Exchange'} request for order ${r.name}` +
      (reason.trim() ? `. Reason: ${reason.trim()}` : '')
    return (
      <section className="ml-[52px] rounded-2xl border border-[#DCDBD5] bg-white p-3 text-sm text-[#2E1F1F]">
        <p className="font-bold text-[#B00E58]">{r.name}</p>
        <ul className="mt-1 space-y-0.5 text-xs text-[#5C3A48]">
          {r.items.map((i, n) => <li key={n}>{i.qty} × {i.title}</li>)}
        </ul>
        <div className="mt-2 leading-[1.45] break-words whitespace-pre-wrap">
          <RichText text={rt[purpose]} />
        </div>
        <p className="mt-2 text-xs text-[#5C3A48]">{rt.rule}</p>
        <a href={`https://wa.me/${RETURN_WHATSAPP}?text=${encodeURIComponent(note)}`} target="_blank" rel="noopener noreferrer"
          className="mt-3 block rounded-md bg-[#D7116A] py-2 text-center text-sm font-semibold text-white hover:bg-[#A80852]">
          {rt.chat}
        </a>
        <button type="button" onClick={() => setState({ busy: false, error: '', result: null })}
          className="mt-3 cursor-pointer text-xs font-semibold text-[#B00E58] underline">{t.again}</button>
      </section>
    )
  }
  if (r) {
    const step = STAGE_STEP[r.stage]
    return (
      <section className="ml-[52px] max-w-[78%] rounded-2xl border border-[#DCDBD5] bg-white p-3 text-sm text-[#2E1F1F]">
        <p className="font-bold text-[#B00E58]">{r.name}</p>
        <p className={`mt-1 font-medium ${r.stage === 'cancelled' || r.stage === 'returned' ? 'text-[#B3261E]' : ''}`}>{t.stages[r.stage]}</p>
        {step !== undefined && (
          <ol className={`mt-3 grid ${lang === 'ta' ? 'grid-cols-2 gap-y-2' : 'grid-cols-4'} gap-x-1 text-center text-[10px] leading-tight`}>
            {t.steps.map((label, i) => (
              <li key={label}>
                <span className={`mx-auto mb-1 block h-1.5 rounded-full ${i <= step ? 'bg-[#CE0570]' : 'bg-[#E6E4DE]'}`} />
                <span className={i <= step ? 'font-semibold text-[#B00E58]' : 'text-[#6B4A57]'}>{label}</span>
              </li>
            ))}
          </ol>
        )}
        <ul className="mt-3 space-y-0.5 text-xs text-[#5C3A48]">
          {r.items.map((i, n) => (
            <li key={n} className="flex justify-between gap-2">
              <span>{i.qty} × {i.title}</span>
              {purpose === 'details' && i.price != null && <span className="shrink-0 font-semibold">{rupees(i.price)}</span>}
            </li>
          ))}
        </ul>
        {purpose === 'details' && (
          <div className="mt-2 text-xs text-[#5C3A48]">
            <p>{dt.date}: {day(r.placed_at)}</p>
            {r.total != null && <p className="font-bold text-[#A80852]">{dt.total}: {rupees(r.total)}</p>}
          </div>
        )}
        <p className="mt-2 text-xs text-[#5C3A48]">{t.payment}: {r.payment}</p>
        {r.estimated_delivery && r.stage !== 'delivered' && r.stage !== 'cancelled' && (
          <p className="text-xs text-[#5C3A48]">{t.est}: {day(r.estimated_delivery)}</p>
        )}
        {r.tracking.map((tr) => (
          <p key={tr.number} className="mt-1 text-xs">
            {tr.company} {tr.number}{' '}
            {isWebUrl(tr.url) && <a href={tr.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-[#CE0570] underline">{t.track} ↗</a>}
          </p>
        ))}
        <button type="button" onClick={() => setState({ busy: false, error: '', result: null })}
          className="mt-3 cursor-pointer text-xs font-semibold text-[#B00E58] underline">{t.again}</button>
      </section>
    )
  }
  return (
    <form onSubmit={submit} className="ml-[52px] max-w-[78%] space-y-2 rounded-2xl border border-[#DCDBD5] bg-[#F5F4F0] p-3">
      <div className="flex flex-col gap-2">
        <p className="text-xs font-semibold text-[#B00E58]">{t.label}</p>
        <input value={order} onChange={(e) => setOrder(e.target.value)} maxLength={20} inputMode="numeric" autoFocus={!saved} placeholder={t.order} aria-label={t.label}
          className={`${field} border-2 !border-[#D7116A] focus:ring-2 focus:ring-[#D7116A]/25`} />
        <p className="text-xs leading-snug text-[#5C3A48]">{t.hint}</p>
        {isReturn && <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} placeholder={rt.reason} aria-label={rt.reason} className={field} />}
      </div>
      {state.error && <p role="alert" className="text-xs text-[#B3261E]">{state.error}</p>}
      <button type="submit" disabled={state.busy}
        className="w-full cursor-pointer rounded-md bg-[#D7116A] py-2 text-sm font-semibold text-white hover:bg-[#A80852] disabled:opacity-60">
        {state.busy ? t.busy : t.go}
      </button>
    </form>
  )
}

// Asked when the customer taps X: Close wipes the chat, Minimize keeps it.
const CLOSE_TEXT = {
  en: { title: 'Close or minimize?', body: 'Closing ends this chat and clears your chat history. Minimize hides the chat and keeps it, so you can continue later.',
        minimize: 'Minimize', close: 'Close anyway', keep: 'Keep chatting' },
  ta: { title: 'மூடவா அல்லது சிறிதாக்கவா?', body: 'மூடினால் இந்த உரையாடலும் வரலாறும் அழிந்துவிடும். சிறிதாக்கினால் உரையாடல் அப்படியே இருக்கும், பிறகு தொடரலாம்.',
        minimize: 'சிறிதாக்கு', close: 'மூடு', keep: 'தொடர்ந்து பேசு' },
  tanglish: { title: 'Close pannanuma, minimize pannanuma?', body: 'Close panna indha chat-oda history ellam clear aagidum. Minimize panna chat appadiye irukkum, apram continue pannalam.',
        minimize: 'Minimize', close: 'Close anyway', keep: 'Keep chatting' },
}

const NEW_TEXT = {
  en: { button: 'New chat', title: 'Start a new chat?', body: 'Your current chat and its information will be cleared.', minimize: 'Continue chat', close: 'New chat' },
  ta: { button: 'புதிய சாட்', title: 'புதிய சாட் தொடங்கவா?', body: 'தற்போதைய உரையாடலும் அதிலுள்ள தகவல்களும் அழிந்துவிடும்.', minimize: 'தொடரவும்', close: 'புதிய சாட்' },
  tanglish: { button: 'New chat', title: 'Pudhu chat start pannava?', body: 'Ippo irukka chat-um adhula irukka information-um clear aagidum.', minimize: 'Continue chat', close: 'New chat' },
}

const HEADER_BTN = 'grid size-8 cursor-pointer place-items-center rounded-full bg-white/15 text-white transition hover:bg-white/30 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white'
function CloseConfirm({ lang, onMinimize, onClose, onCancel }) {
  const t = PAGE ? (NEW_TEXT[lang] ?? NEW_TEXT.en) : (CLOSE_TEXT[lang] ?? CLOSE_TEXT.en)
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onCancel()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onCancel])
  return (
    <div className="absolute inset-0 z-20 grid place-items-center bg-[#2E1F1F]/40 p-5" onClick={onCancel}>
      <div role="alertdialog" aria-modal="true" aria-labelledby="close-title" aria-describedby="close-body"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-[320px] rounded-2xl bg-white p-4 text-[#2E1F1F] shadow-[0_10px_40px_rgba(0,0,0,0.25)]">
        <p id="close-title" className="text-base font-bold text-[#B00E58]">{t.title}</p>
        <p id="close-body" className="mt-1.5 text-sm leading-snug text-[#5C3A48]">{t.body}</p>
        <div className="mt-4 flex gap-2">
          <button type="button" autoFocus onClick={PAGE ? onCancel : onMinimize}
            className="flex-1 cursor-pointer rounded-md border border-[#D7116A] bg-white py-2 text-sm font-semibold text-[#B00E58] hover:bg-[#F5F4F0]">{t.minimize}</button>
          <button type="button" onClick={onClose}
            className="flex-1 cursor-pointer rounded-md bg-[#D7116A] py-2 text-sm font-semibold text-white hover:bg-[#A80852]">{t.close}</button>
        </div>
        {!PAGE && <button type="button" onClick={onCancel}
          className="mt-3 w-full cursor-pointer text-center text-xs font-semibold text-[#6B4A57] underline">{t.keep}</button>}
      </div>
    </div>
  )
}

function TailoringCard({ groups, lang }) {
  const tamil = lang === 'ta'
  return (
    <div className="ml-[52px] max-w-[270px] overflow-hidden rounded-2xl border border-[#F2C9DA] bg-white text-[#2E1F1F]">
      <p className="bg-[#CE0570] px-3.5 py-2 text-sm font-bold text-white">
        {tamil ? 'தையல் விலை விவரம்' : 'Tailoring Details'}
      </p>
      {groups.map((group) => (
        <div key={group.title} className="border-b border-[#F6E3EB] px-3.5 py-2">
          <p className="text-[10px] font-bold tracking-wide text-[#B00E58] uppercase">
            {group.title}{group.note && <span className="font-normal normal-case"> · {group.note}</span>}
          </p>
          {group.rows.map((row) => (
            <div key={row.name} className="flex justify-between gap-3 py-0.5 text-sm">
              <span>{row.name}</span>
              {row.price && <span className="font-bold">+ ₹{row.price}</span>}
            </div>
          ))}
        </div>
      ))}
      <p className="bg-[#FCE7F0] px-3.5 py-2 text-[11px]">
        {tamil ? 'Product page-ல் Customise அழுத்தி தேர்வு செய்யலாம்' : 'Select with Customise on the product page'}
      </p>
    </div>
  )
}

const PAGE_SIZE = 3 // product cards shown at once

export function Message({ message, onVote, chips, onChip, onView, lang }) {
  const [shown, setShown] = useState(PAGE_SIZE)
  if (message.role === 'user') {
    return (
      <div className="flex justify-end gap-2">
        <div className="flex max-w-[75%] flex-col items-end">
          {message.image && (
            <img src={message.image} alt="Uploaded product" className="mb-1 max-h-44 rounded-2xl rounded-br-[4px] border-2 border-[#CE0570] object-contain" />
          )}
          {message.text && (
            <p className="rounded-2xl rounded-br-[4px] bg-[#CE0570] px-5 py-2 text-sm break-words whitespace-pre-wrap text-white">{message.text}</p>
          )}
          <span className="mt-1 flex items-center gap-1 text-[10px] text-[#6B4A57]">
            {message.time} <CheckCheck className="size-3.5 text-[#CE0570]" />
          </span>
        </div>
        <span className="mt-1 grid size-[26px] shrink-0 place-items-center rounded-full bg-[#B00E58] text-white">
          <User className="size-4" />
        </span>
      </div>
    )
  }
  return (
    <div className="space-y-2">
      <div className="flex gap-3">
        <BotAvatar />
        <div className="max-w-[78%] min-w-0">
          <div className="w-fit rounded-2xl bg-[#EFEEE9] px-3.5 py-2 text-sm leading-[1.45] break-words whitespace-pre-wrap text-[#2E1F1F]">
            <RichText text={message.text} />
          </div>
          <div className="mt-1 flex items-center gap-2 text-[10px] text-[#6B4A57]">
            <span>{message.time}</span>
          </div>
        </div>
      </div>
      {message.products?.length > 0 && (
        <>
          {Array.from({ length: Math.ceil(Math.min(shown, message.products.length) / PAGE_SIZE) }, (_, row) => (
            <Carousel key={row}>
              {message.products.slice(row * PAGE_SIZE, (row + 1) * PAGE_SIZE)
                .map((p) => <ProductCard key={p.product_url} product={p} onView={onView} />)}
            </Carousel>
          ))}
          {message.products.length > shown && (
            <button type="button" onClick={() => setShown((n) => n + PAGE_SIZE)}
              className="ml-[52px] rounded-full border border-[#D7116A] bg-white px-4 py-1.5 text-xs font-bold text-[#B00E58] hover:bg-[#FCE7F0]">
              See more
            </button>
          )}
        </>
      )}
      {message.tailoring?.length > 0 && <TailoringCard groups={message.tailoring} lang={lang} />}
      {message.orderForm && <OrderTrack lang={lang} purpose={message.orderPurpose} saved={message.orderCheck} />}
      {message.collections?.length > 0 && <CollectionLinks collections={message.collections} />}
      {message.stores?.length > 0 && (
        <Carousel>
          {message.stores.map((s) => <StoreCard key={s.city} store={s} />)}
        </Carousel>
      )}
      {chips?.length > 0 && (
        <div className="ml-[52px] flex flex-wrap gap-1.5">
          {chips.map((chip) => (
            <button key={chip} type="button" onClick={() => onChip(chip)}
              className="cursor-pointer rounded-md border border-[#DCDBD5] bg-white px-3 py-1.5 text-xs font-medium text-[#B00E58] hover:border-[#D7116A] hover:bg-[#F5F4F0]">
              {chip}
            </button>
          ))}
        </div>
      )}
      {message.fromApi && onVote && (
        <div className="ml-[52px] flex items-center gap-2 text-[#6B4A57]">
          {[[true, ThumbsUp, 'Helpful'], [false, ThumbsDown, 'Not helpful']].map(([value, Icon, label]) => (
            <button key={label} type="button" aria-label={label} title={label} aria-pressed={message.vote === value}
              onClick={() => onVote(message, value)}
              className={`cursor-pointer rounded-full p-1 ${message.vote === value ? 'bg-[#D7116A] text-white' : 'hover:bg-[#EFEEE9]'}`}>
              <Icon className="size-3.5" />
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export default function App() {
  const [saved] = useState(loadSaved)
  const [open, setOpen] = useState(() => PAGE || Boolean(saved?.open))
  const [messages, setMessages] = useState(() => saved?.messages ?? [])
  const [input, setInput] = useState('')
  const [lang, setLang] = useState(() => saved?.lang ?? null)
  const [teaser, setTeaser] = useState(() => {
    try { return !sessionStorage.getItem(TEASER_KEY) } catch { return true }
  })
  const [moreLangs, setMoreLangs] = useState(false) // showing Thanglish, Hindi, Telugu, Malayalam
  const [loading, setLoading] = useState(false)
  const sessionId = useRef(saved?.session ?? newSessionId())
  useEffect(() => {
    const onClick = (e) => { if (e.target.closest?.('a[href^="https://wa.me/"]')) trackWhatsApp(sessionId.current) }
    document.addEventListener('click', onClick, true)
    return () => document.removeEventListener('click', onClick, true)
  }, [])
  const scrollRef = useRef(null)
  const fileRef = useRef(null)
  const [dragging, setDragging] = useState(false)
  const [pending, setPending] = useState(null) // photo waiting for the Send button
  const [confirmClose, setConfirmClose] = useState(false) // "Close or minimize?" question is showing

  useEffect(() => {
    chatSession = sessionId.current
    try {
      localStorage.setItem(SAVE_KEY, JSON.stringify({
        at: Date.now(), open: PAGE ? Boolean(saved?.open) : open, lang, session: sessionId.current,
        messages: messages.slice(-30).map((m) => ({ ...m, image: undefined })),
      }))
    } catch { /* storage blocked: the chat just starts fresh */ }
  }, [messages, open, lang])

  // The greeting is still being "typed": welcome first, then the language question.
  const introPending = messages.length < INTRO.length && !messages.some((m) => m.role === 'user')

  useEffect(() => {
    if (!open || !introPending) return
    const step = messages.length
    const timer = setTimeout(() => {
      setMessages((all) => (all.length === step ? [...all, { ...INTRO[step], time: now() }] : all))
    }, 600)
    return () => clearTimeout(timer)
  }, [open, introPending, messages.length])

  // Tell the Shopify page to resize the iframe.
  useEffect(() => {
    if (EMBED && !PAGE) window.parent.postMessage({ type: 'kc-chat', open, teaser: !open && teaser, ...TEASER_SIZE }, '*')
  }, [open, teaser])

  function hideTeaser() {
    setTeaser(false)
    try { sessionStorage.setItem(TEASER_KEY, '1') } catch { /* private mode: it just shows again next time */ }
  }

  // Bring the newest user message to the top, so long replies are read from the start.
  useEffect(() => {
    const box = scrollRef.current
    if (!box || messages.length < 2) return
    const last = box.querySelector('[data-last-user]')
    if (last) box.scrollTo({ top: last.offsetTop - 12, behavior: 'smooth' })
  }, [messages, loading, open])

  async function send(text, action) {
    const message = text.trim()
    if (!message || loading || introPending) return
    const session = sessionId.current
    const add = (entry) => setMessages((all) => [...all, { id: newSessionId(), time: now(), ...entry }])

    add({ role: 'user', text: message })
    setInput('')
    setLoading(true)
    try {
      const res = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message, session_id: session, action, lang }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      if (!data.order_form) shareRef(session) // only tracking an order is not shopping
      if (session !== sessionId.current) return // chat was closed meanwhile
      add({
        role: 'bot', text: data.reply, products: data.products, chips: data.quick_replies,
        collections: data.collections, stores: data.stores, tailoring: data.tailoring, orderForm: data.order_form, orderPurpose: data.order_purpose, fromApi: true,
      })
    } catch {
      if (session !== sessionId.current) return
      add({ role: 'bot', text: 'Sorry, I could not connect. Please try again, or call +91 94882 02320 or WhatsApp +91 63841 11286.' })
    } finally {
      if (session === sessionId.current) setLoading(false)
    }
  }

  // Upload button, paste and drag & drop only attach the photo. Nothing is sent yet.
  function attachImage(file) {
    if (!file) return
    if (!/^image\/(jpeg|png|webp)$/.test(file.type)) {
      const text = 'Please share a JPG, PNG or WEBP photo.'
      setMessages((all) => [...all, { id: newSessionId(), time: now(), role: 'bot', text }])
      return
    }
    removePending()
    setPending({ file, url: URL.createObjectURL(file) })
  }

  function removePending() {
    if (pending) URL.revokeObjectURL(pending.url)
    setPending(null)
  }

  // Runs only when the user presses Send (or Enter).
  async function sendImage() {
    if (!pending || loading || introPending) return
    const { file, url } = pending
    const text = input.trim() // the photo and the typed text go as one message
    const session = sessionId.current
    const add = (entry) => setMessages((all) => [...all, { id: newSessionId(), time: now(), ...entry }])
    setPending(null)
    setInput('')

    add({ role: 'user', image: url, text })
    setLoading(true)
    try {
      const form = new FormData()
      form.append('file', await compressImage(file), 'upload.jpg')
      form.append('session_id', session)
      form.append('message', text)
      form.append('lang', lang ?? '')
      const res = await fetch(`${API_URL}/image`, { method: 'POST', body: form })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      shareRef(session)
      if (session !== sessionId.current) return // chat was closed meanwhile
      add({
        role: 'bot', text: data.reply, products: data.products, chips: data.quick_replies,
        collections: data.collections, stores: data.stores, tailoring: data.tailoring, orderForm: data.order_form,
        orderPurpose: data.order_purpose, fromApi: true,
      })
    } catch {
      if (session !== sessionId.current) return
      add({ role: 'bot', text: 'Sorry, I could not read that photo. Please try another one, or call +91 94882 02320 or WhatsApp +91 63841 11286.' })
    } finally {
      if (session === sessionId.current) setLoading(false)
    }
  }

  // Picking a language is handled here, so it costs no AI call.
  function chooseLanguage({ code, label, ready }) {
    setLang(code)
    setMessages((all) => [...all,
    { id: newSessionId(), time: now(), role: 'user', text: label },
    { id: newSessionId(), time: now(), role: 'bot', text: ready, quickLinks: true },
    ])
  }

  function vote(target, helpful) {
    setMessages((all) => all.map((m) => (m.id === target.id ? { ...m, vote: helpful } : m)))
    const index = messages.findIndex((m) => m.id === target.id)
    const question = messages.slice(0, index).findLast((m) => m.role === 'user')?.text ?? ''
    fetch(API_URL.replace(/chat$/, 'feedback'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: sessionId.current, message_id: target.id, helpful,
        question: question.slice(0, 1000), reply: target.text.slice(0, 2000),
      }),
    }).catch(() => { }) // a lost vote must not disturb the chat
  }

  function handlePick(event) {
    const file = event.target.files?.[0]
    event.target.value = '' // allow picking the same photo again
    attachImage(file)
  }

  function handlePaste(event) {
    const file = event.clipboardData.files[0]
    if (!file) return // normal text paste
    event.preventDefault()
    attachImage(file)
  }

  const hasFiles = (event) => event.dataTransfer.types.includes('Files')

  function handleDragOver(event) {
    if (!hasFiles(event)) return
    event.preventDefault() // without this the browser opens the file
    setDragging(true)
  }

  function handleDragLeave(event) {
    if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false)
  }

  function handleDrop(event) {
    if (!hasFiles(event)) return
    event.preventDefault()
    setDragging(false)
    attachImage(event.dataTransfer.files[0])
  }

  // Close = end the conversation. Minimize = hide and keep it.
  function closeChat() {
    sessionId.current = newSessionId()
    setMessages([])
    setLang(null)
    setMoreLangs(false)
    setInput('')
    removePending()
    setLoading(false)
    setConfirmClose(false)
    if (!PAGE) setOpen(false) // on the page, Close just starts a new chat
  }

  function minimizeChat() {
    setConfirmClose(false)
    setOpen(false)
  }

  // Going to a product page: minimize first (saved right away), so the next page opens with the chat closed.
  function viewProduct() {
    if (!PAGE) flushSync(() => setOpen(false))
  }

  // Drag the closed chat button on the website. The button lives in an iframe, so
  // the Shopify page moves it (theme snippet kc-chat-position.liquid).
  const drag = useRef(null)
  const dragged = useRef(false)

  function startDrag(event) {
    dragged.current = false
    if (!EMBED || PAGE || open || event.button !== 0) return
    drag.current = { x: event.screenX, y: event.screenY }
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  function moveDrag(event, done = false) {
    if (!drag.current) return
    const dx = event.screenX - drag.current.x
    const dy = event.screenY - drag.current.y
    if (dragged.current || Math.hypot(dx, dy) > 8) { // a small shake is still a tap
      dragged.current = true
      window.parent.postMessage({ type: 'kc-drag', dx, dy, done }, '*')
    }
    if (done) drag.current = null
  }

  const chips = !loading ? messages.at(-1)?.chips : null
  const lastUserId = messages.findLast((m) => m.role === 'user')?.id

  return (
    <main className={`min-h-dvh font-sans ${EMBED ? '' : 'bg-[#FAF9F6]'}`}>
      {!EMBED && <div className="h-9 bg-[#EFEEE9]" />}
      {!EMBED && <div className="h-[11px] bg-[#CE0570]" />}

      {open && (
        <section aria-label="Customer Support chat"
          onPaste={handlePaste} onDragOver={handleDragOver} onDragLeave={handleDragLeave} onDrop={handleDrop}
          className={`fixed flex flex-col overflow-hidden rounded-[22px] bg-[#FAF9F6] shadow-[0_10px_40px_rgba(120,0,50,0.18)] ${EMBED
            ? (PAGE ? 'inset-0 !rounded-none !shadow-none' : 'inset-x-2 top-2 bottom-[74px]')
            : 'right-3 bottom-[84px] h-[586px] max-h-[calc(100dvh-96px)] w-[400px] max-w-[calc(100vw-24px)] sm:right-[59px] sm:bottom-[79px]'}`}>
          {dragging && (
            <div className="pointer-events-none absolute inset-2 z-10 flex flex-col items-center justify-center gap-2 rounded-[18px] border-2 border-dashed border-[#D7116A] bg-[#FAF9F6]/95 text-[#B00E58]">
              <ImagePlus className="size-9" />
              <p className="text-sm font-semibold">Drop your photo here</p>
            </div>
          )}

          <header className={`relative flex h-[74px] shrink-0 items-center gap-2.5 overflow-hidden bg-[#CE0570] text-white ${PAGE ? 'pl-[max(20px,calc((100%-860px)/2))] pr-[max(112px,calc((100%-860px)/2))]' : 'pl-5 pr-[116px]'}`}>
            <TempleOverlay />
            {LOGO ? (
              <img src={LOGO} alt="K. Chinnadurai & Co" className="relative size-[46px] shrink-0 rounded-full border-2 border-white object-cover" />
            ) : (
              <div className="relative grid size-[46px] shrink-0 place-items-center rounded-full bg-white">
                <span className="text-xl font-bold text-[#CE0570]">KC</span>
              </div>
            )}
            <div className="h-9 w-px bg-white/25" />
            <div className="relative min-w-0">
              <h1 className="truncate text-[17px] leading-tight font-bold min-[400px]:text-lg">Customer Support</h1>
              <p className="truncate text-[11px] text-white/90">Ask us anything, we're here to help!</p>
            </div>
            <div className={`absolute flex ${PAGE ? 'top-1/2 right-4 -translate-y-1/2 gap-3' : 'top-2.5 right-2 gap-1'}`}>
              {!PAGE && <button type="button" aria-label="Minimize chat" title="Minimize" onClick={() => setOpen(false)} className={HEADER_BTN}><Minus className="size-[18px]" /></button>}
              {!PAGE && <button type="button" aria-label="Open the full chat page" title="Open full chat page" onClick={() => window.open(CHAT_PAGE_URL, LINK_TARGET)} className={HEADER_BTN}><ExternalLink className="size-4" /></button>}
              {PAGE ? (
                <button type="button" onClick={() => setConfirmClose(true)}
                  className="cursor-pointer rounded-md border border-white/80 px-3 py-1.5 text-xs font-semibold hover:bg-white/15">
                  {(NEW_TEXT[lang] ?? NEW_TEXT.en).button}
                </button>
              ) : (
                <button type="button" aria-label="Close chat" title="Close" onClick={() => setConfirmClose(true)} className={HEADER_BTN}><X className="size-[18px]" /></button>
              )}
            </div>
          </header>

          <div ref={scrollRef} aria-live="polite" className={`relative flex-1 space-y-3 overflow-y-auto pt-5 pb-2 [scrollbar-width:thin] ${PAGE ? 'px-[max(16px,calc((100%-860px)/2))]' : 'px-4'}`}>
            {messages.map((m, i) => (
              <div key={m.id} data-last-user={m.id === lastUserId ? '' : undefined} className="space-y-3">
                <Message message={m} lang={lang} onVote={vote} onView={viewProduct} chips={i === messages.length - 1 ? chips : null}
                  onChip={(chip) => (chip === 'Video Call Shopping' ? window.open(VIDEO_CALL_URL, LINK_TARGET)
                    : chip === 'WhatsApp us' ? (trackWhatsApp(sessionId.current), window.open(`https://wa.me/91${SUPPORT_WHATSAPP}`, '_blank')) : send(chip))} />
                {m.askLang && !lang && (
                  <div className="ml-[52px] flex flex-wrap gap-1.5">
                    {(moreLangs ? OTHER_LANGUAGES : MAIN_LANGUAGES).map((option) => (
                      <button key={option.code} type="button" disabled={loading} onClick={() => chooseLanguage(option)}
                        className={LANG_BUTTON}>
                        {option.label}
                      </button>
                    ))}
                    <button type="button" onClick={() => setMoreLangs(!moreLangs)} className={LANG_BUTTON}>
                      {moreLangs ? '← Back' : 'Other languages'}
                    </button>
                  </div>
                )}
                {m.quickLinks && (
                  <QuickLinks disabled={loading} lang={lang}
                    onSelect={(message, action) => (action === 'photo' ? fileRef.current?.click() : send(message, action))} />
                )}
              </div>
            ))}
            {(loading || introPending) && (
              <div className="flex gap-3" role="status" aria-label="Assistant is typing">
                <BotAvatar />
                <div className="flex items-center gap-1 rounded-2xl bg-[#EFEEE9] px-4 py-3">
                  {[0, 150, 300].map((d) => (
                    <span key={d} className="size-1.5 animate-bounce rounded-full bg-[#CE0570]" style={{ animationDelay: `${d}ms` }} />
                  ))}
                </div>
              </div>
            )}
          </div>

          {pending && (
            <div className="mx-3 mb-2 flex shrink-0 items-center gap-3 rounded-2xl border border-[#DCDBD5] bg-white p-2">
              <img src={pending.url} alt="Selected photo" className="size-14 rounded-lg object-cover" />
              <p className="flex-1 text-xs text-[#5C3A48]">Photo attached. Add a message or just press send.</p>
              <button type="button" aria-label="Remove photo" onClick={removePending} className="cursor-pointer text-[#B00E58]">
                <X className="size-4" />
              </button>
            </div>
          )}

          <form onSubmit={(e) => { e.preventDefault(); pending ? sendImage() : send(input) }}
            className={`flex h-[45px] shrink-0 items-center gap-3 rounded-lg border border-[#DCDBD5] bg-[#FFFFFF] pr-1 pl-4 focus-within:border-[#D7116A] ${PAGE ? 'w-[calc(100%-32px)] max-w-[860px] self-center' : 'mx-3'}`}>
            <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={handlePick} />
            <button type="button" disabled={loading} onClick={() => fileRef.current?.click()}
              title="Upload a product photo" aria-label="Upload a product photo"
              className="cursor-pointer text-[#2E1F1F] disabled:opacity-50">
              <ImagePlus className="size-[19px]" />
            </button>
            <input value={input} onChange={(e) => setInput(e.target.value)} maxLength={1000}
              placeholder={pending ? 'Ask about this photo (optional)' : 'Type or paste a photo...'} aria-label="Type your message"
              className="min-w-0 flex-1 bg-transparent text-sm text-[#2E1F1F] outline-none placeholder:text-[#8F6B78]" />
            <button type="submit" aria-label="Send message" disabled={loading || introPending}
              className="grid size-[37px] shrink-0 cursor-pointer place-items-center rounded-md bg-[#D7116A] text-white hover:bg-[#A80852] disabled:opacity-60">
              <svg viewBox="0 0 24 24" className="size-5 fill-current" aria-hidden="true">
                <path d="M21.500 3 2.500 10.800l6 2.400L18 6.500l-7.500 8.300v5.700l3.200-3.800 4.300 1.800z" />
              </svg>
            </button>
          </form>

          <footer className="flex h-10 shrink-0 items-center gap-2 px-10 text-[10px] text-[#5C3A48]">
            <span className="h-px flex-1 bg-[#DCDBD5]" />
            <ShieldCheck className="size-4 fill-[#2FA83C] text-white" />
            Powered by AI • 24/7 Support
            <span className="h-px flex-1 bg-[#DCDBD5]" />
          </footer>

          {confirmClose && <CloseConfirm lang={lang} onMinimize={minimizeChat} onClose={closeChat} onCancel={() => setConfirmClose(false)} />}
        </section>
      )}

      {!PAGE && !open && teaser && (
        <div className={`fixed flex items-center gap-2 rounded-2xl bg-[#CE0570] py-2 pr-2.5 pl-3.5 text-sm font-medium text-white shadow-[0_2px_6px_rgba(0,0,0,0.25)] ${EMBED ? 'right-[11px] bottom-[82px]' : 'right-[18px] bottom-[100px]'}`}>
          <button type="button" onClick={() => setOpen(true)} className="cursor-pointer whitespace-nowrap">How can I help you?</button>
          <button type="button" aria-label="Dismiss" onClick={hideTeaser} className="cursor-pointer text-white/90 hover:text-white"><X className="size-4" /></button>
          <span aria-hidden="true" className="absolute -bottom-1 right-6 size-3 rotate-45 bg-[#CE0570]" />
        </div>
      )}

      {!PAGE && <button type="button" aria-label={open ? 'Minimize chat' : 'Open chat'} onClick={() => { if (!dragged.current) setOpen(!open) }}
        onPointerDown={startDrag} onPointerMove={moveDrag}
        onPointerUp={(e) => moveDrag(e, true)} onPointerCancel={(e) => moveDrag(e, true)}
        style={{ width: LAUNCHER_SIZE, height: LAUNCHER_SIZE }}
        className={`fixed cursor-pointer touch-none overflow-hidden rounded-full border-2 border-white bg-[#EFEEE9] shadow-[0_2px_6px_rgba(0,0,0,0.3)] transition hover:scale-105 ${EMBED ? 'right-[11px] bottom-[11px]' : 'right-[18px] bottom-[28px]'}`}>
        <img src={LAUNCHER_SRC} alt="" draggable={false} className="size-full object-cover" />
      </button>}
    </main>
  )
}