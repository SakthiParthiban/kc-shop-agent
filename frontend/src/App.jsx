import { useEffect, useRef, useState } from 'react'
import {
  ArrowUpRight, CheckCheck, ChevronRight, Headset, ImagePlus, MessageCircleMore, Minus,
  ShieldCheck, Sparkle, Store, Tag, Truck, User, X, Heart, ShoppingCart, ThumbsDown, ThumbsUp,
} from 'lucide-react'

const API_URL = import.meta.env.DEV ? 'http://localhost:8000/api/chat' : '/api/chat'

const EMBED = new URLSearchParams(window.location.search).has('embed')
const LINK_TARGET = EMBED ? '_top' : '_blank' // store pages open in the same tab
const SAVE_KEY = 'kc-chat'

function loadSaved() {
  try {
    const data = JSON.parse(localStorage.getItem(SAVE_KEY))
    return data && Date.now() - data.at < 24 * 60 * 60 * 1000 ? data : null
  } catch {
    return null
  }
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

const QUICK_LINKS = [
  { label: 'Browse Collections', icon: DressIcon, message: 'Show me your collections', action: 'collections' },
  { label: 'Shipping Info', icon: Truck, message: 'What are the shipping and COD rules?', action: 'shipping' },
  { label: 'Offers & Deals', icon: Tag, message: 'Show me current offers and deals', action: 'offers' },
  { label: 'Video Call Shopping', icon: Headset, message: 'I want to book Video Call Shopping', action: 'video' },
  { label: 'Search by Photo', icon: ImagePlus, action: 'photo' },
  { label: 'Our Showrooms', icon: Store, message: 'Show me your showrooms', action: 'stores' },
]

const now = () => new Date().toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })
const newSessionId = () => `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
const welcome = () => ({ id: 'welcome', role: 'bot', text: 'Hello! 👋 Welcome to K. Chinnadurai & Co.\nWhich language do you prefer?', time: now() })
const LANGUAGES = [
  { code: 'en', label: 'English', ready: 'Great! How can I help you today?' },
  { code: 'ta', label: 'தமிழ்', ready: 'சரி! இன்று நான் எப்படி உதவலாம்?' },
  { code: 'tanglish', label: 'Thanglish', ready: 'Super! Sollunga, enna paakkareenga?' },
  { code: 'hi', label: 'हिन्दी', ready: 'ठीक है! आज मैं आपकी कैसे मदद करूँ?' },
  { code: 'te', label: 'తెలుగు', ready: 'సరే! ఈరోజు మీకు ఎలా సహాయం చేయగలను?' },
  { code: 'ml', label: 'മലയാളം', ready: 'ശരി! ഇന്ന് ഞാൻ എങ്ങനെ സഹായിക്കണം?' },
]
// Quick link labels per language, in QUICK_LINKS order. First item is the heading.
const LABELS = {
  en: ['Quick Links', 'Browse Collections', 'Shipping Info', 'Offers & Deals', 'Video Call Shopping', 'Search by Photo', 'Our Showrooms'],
  ta: ['விரைவு இணைப்புகள்', 'கலெக்ஷன்கள்', 'டெலிவரி விவரம்', 'சலுகைகள்', 'வீடியோ கால் ஷாப்பிங்', 'போட்டோ தேடல்', 'ஷோரூம்கள்'],
  tanglish: ['Quick Links', 'Collections paakka', 'Delivery details', 'Offers', 'Video Call Shopping', 'Photo vechu thedu', 'Namma showrooms'],
  hi: ['क्विक लिंक्स', 'कलेक्शन देखें', 'डिलीवरी जानकारी', 'ऑफ़र', 'वीडियो कॉल शॉपिंग', 'फोटो से खोजें', 'हमारे शोरूम'],
  te: ['క్విక్ లింక్స్', 'కలెక్షన్లు', 'డెలివరీ వివరాలు', 'ఆఫర్లు', 'వీడియో కాల్ షాపింగ్', 'ఫోటోతో వెతకండి', 'మా షోరూమ్‌లు'],
  ml: ['ക്വിക്ക് ലിങ്കുകൾ', 'കളക്ഷനുകൾ', 'ഡെലിവറി വിവരം', 'ഓഫറുകൾ', 'വീഡിയോ കോൾ ഷോപ്പിംഗ്', 'ഫോട്ടോ വഴി തിരയൂ', 'ഷോറൂമുകൾ'],
}

// Cart and wishlist run on the Shopify page (the theme snippet), not inside the iframe.
const STORE_ORIGINS = /^https:\/\/((www\.)?kchinnaduraiandco\.com|[a-z0-9-]+\.myshopify\.com|[a-z0-9-]+\.shopifypreview\.com)$/

function askStore(action, handle) {
  return new Promise((resolve) => {
    const id = `${Date.now()}-${Math.random()}`
    const done = (result) => {
      clearTimeout(timer)
      window.removeEventListener('message', onMessage)
      resolve(result)
    }
    const onMessage = (e) => {
      if (e.source !== window.parent || !STORE_ORIGINS.test(e.origin)) return
      if (e.data?.type === 'kc-result' && e.data.id === id) done(e.data)
    }
    const timer = setTimeout(() => done({ status: 'error' }), 8000)
    window.addEventListener('message', onMessage)
    window.parent.postMessage({ type: 'kc-action', action, handle, id }, '*')
  })
}

function CardActions({ product }) {
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const handle = product.product_url.split('/products/')[1]?.split(/[?#]/)[0]
  if (!EMBED || !handle) return null

  async function run(action) {
    setBusy(true)
    setResult({ ...(await askStore(action, handle)), action })
    setBusy(false)
  }

  const link = 'block text-center text-[11px] font-semibold text-[#B0004C] underline'
  const status = result?.status
  return (
    <div className="space-y-1">
      <div className="flex gap-1">
        <button type="button" disabled={busy} onClick={() => run('cart')} aria-label="Add to cart" title="Add to cart"
          className="flex flex-1 cursor-pointer justify-center rounded-full border border-[#B8004C] py-1 text-[#B8004C] disabled:opacity-50">
          <ShoppingCart className="size-4" />
        </button>
        <button type="button" disabled={busy} onClick={() => run('wishlist')} aria-label="Add to wishlist" title="Add to wishlist"
          className="flex flex-1 cursor-pointer justify-center rounded-full border border-[#B8004C] py-1 text-[#B8004C] disabled:opacity-50">
          <Heart className={`size-4 ${status === 'saved' ? 'fill-current' : ''}`} />
        </button>
      </div>
      {status === 'added' && <a href={result.url} target="_top" className={link}>Added ✓ View cart</a>}
      {status === 'saved' && <p className="text-center text-[11px] text-[#1E7A2C]">Saved ✓</p>}
      {status === 'login' && <a href={result.url} target="_top" className={link}>Login to save</a>}
      {status === 'open' && <a href={product.product_url} target="_top" className={link}>Open to {result.action === 'cart' ? 'choose options' : 'save'}</a>}
      {status === 'soldout' && <p className="text-center text-[11px] text-[#8F6B78]">Sold out</p>}
      {status === 'error' && <p className="text-center text-[11px] text-[#8F6B78]">Please try again</p>}
    </div>
  )
}

const isWebUrl = (url) => /^https?:\/\//i.test(url || '')

/* Turns **bold** and links in the bot reply into real elements (no raw HTML). */
function RichText({ text }) {
  return text.split(/(\*\*[^*]+\*\*|https?:\/\/[^\s)]+)/g).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={i}>{part.slice(2, -2)}</strong>
    if (isWebUrl(part)) {
      return (
        <a key={i} href={part} target="_blank" rel="noopener noreferrer"
          className="font-semibold break-all text-[#B0004C] underline">
          {part.startsWith('https://wa.me/') ? 'Open WhatsApp ↗' : part}
        </a>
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

function BotAvatar() {
  return (
    <div className="relative size-10 shrink-0">
      <img src="/assistant.svg" alt="" className="size-10 rounded-full border border-[#F3D5D0] object-cover" />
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

function ProductCard({ product }) {
  const off = product.compare_at_price > product.price
    ? Math.round((1 - product.price / product.compare_at_price) * 100) : 0
  return (
    <article className="flex w-32 shrink-0 snap-start flex-col overflow-hidden rounded-xl border border-[#EFD9D3] bg-white">
      <div className="aspect-[3/4] w-full bg-[#F7EFEA]">
        {isWebUrl(product.image_url) && (
          <img src={product.image_url} alt={product.title} loading="lazy" className="size-full object-cover" />
        )}
      </div>
      <div className="flex flex-1 flex-col gap-1 p-2">
        <h3 className="line-clamp-2 text-xs leading-snug text-[#2B0A16]" title={product.title}>{product.title}</h3>
        <p className="text-sm font-bold text-[#780032]">₹{Number(product.price).toLocaleString('en-IN')}</p>
        {off > 0 && (
          <p className="text-[11px]">
            <s className="text-[#8F6B78]">₹{Number(product.compare_at_price).toLocaleString('en-IN')}</s>
            <span className="ml-1 font-bold text-[#1E7A2C]">{off}% off</span>
          </p>
        )}
        {isWebUrl(product.product_url) && <CardActions product={product} />}
        {isWebUrl(product.product_url) && (
          <a href={product.product_url} target={LINK_TARGET} rel="noopener noreferrer"
            className="flex items-center justify-center gap-1 rounded-full bg-[#B8004C] py-1.5 text-xs font-semibold text-white hover:bg-[#780032]">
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
          className="flex items-center justify-between gap-1 rounded-[10px] border border-[#ECCFC9] bg-white px-2.5 py-2 text-[11px] font-medium text-[#5C0A2A] hover:border-[#B8004C]">
          {c.title}
          <ChevronRight className="size-3.5 shrink-0 text-[#8A0E3C]" />
        </a>
      ))}
    </div>
  )
}

/* Photo and name open the branch page; buttons open Maps or the dialer. */
function StoreCard({ store }) {
  return (
    <article className="flex w-52 shrink-0 snap-start flex-col overflow-hidden rounded-xl border border-[#EFD9D3] bg-white">
      <a href={store.page_url} target={LINK_TARGET} rel="noopener noreferrer" className="block">
        <img src={store.image_url} alt={`${store.city} showroom`} loading="lazy"
          className="aspect-[16/10] w-full bg-[#F7EFEA] object-cover" />
        <h3 className="px-2 pt-2 font-serif text-sm font-bold text-[#B0004C]">{store.city} ({store.opened})</h3>
      </a>
      <p className="flex-1 px-2 pt-1 text-[11px] leading-snug text-[#5C3A48]">{store.address}</p>
      <div className="flex gap-1.5 p-2">
        <a href={store.directions_url} target="_blank" rel="noopener noreferrer"
          className="flex-1 rounded-full bg-[#B8004C] py-1.5 text-center text-xs font-semibold text-white hover:bg-[#780032]">
          Directions
        </a>
        <a href={`tel:${store.phone}`}
          className="rounded-full border border-[#E3B9B9] px-3 py-1.5 text-xs font-semibold text-[#8A0E3C]">
          Call
        </a>
      </div>
    </article>
  )
}

function QuickLinks({ onSelect, disabled, lang }) {
  const [heading, ...labels] = LABELS[lang] ?? LABELS.en
  return (
    <section className="ml-0 sm:ml-9 rounded-2xl border border-[#F4E1DA] bg-[#FAF3EE] p-2">
      <h2 className="mb-2 flex items-center gap-2 px-1 font-serif text-sm font-bold text-[#8A0E3C]">
        <Sparkle className="size-3.5 fill-current" /> {heading}
      </h2>
      <div className="grid grid-cols-2 gap-1.5">
        {QUICK_LINKS.map(({ label, icon: Icon, message, action }, i) => (
          <button key={label} type="button" disabled={disabled} onClick={() => onSelect(lang && lang !== 'en' ? labels[i] : message, action)}
            className="flex min-h-[34px] min-w-0 cursor-pointer items-center gap-1.5 rounded-[10px] border border-[#ECCFC9] bg-[#FFFAF8] pr-1 pl-2 text-left text-[#5C0A2A] transition hover:border-[#B8004C] hover:bg-white disabled:opacity-50">
            <Icon className="size-4 shrink-0 text-[#A80046]" strokeWidth={2.2} />
            <span className="min-w-0 flex-1 text-[10.5px] leading-tight font-medium tracking-tight">{labels[i] ?? label}</span>
            <ChevronRight className="size-3.5 shrink-0 text-[#8A0E3C]" />
          </button>
        ))}
      </div>
    </section>
  )
}

function Message({ message, onVote }) {
  if (message.role === 'user') {
    return (
      <div className="flex justify-end gap-2">
        <div className="flex max-w-[75%] flex-col items-end">
          {message.image && (
            <img src={message.image} alt="Uploaded product" className="mb-1 max-h-44 rounded-2xl rounded-br-[4px] border-2 border-[#B0004C] object-contain" />
          )}
          {message.text && (
            <p className="rounded-2xl rounded-br-[4px] bg-[#B0004C] px-5 py-2 text-sm break-words whitespace-pre-wrap text-white">{message.text}</p>
          )}
          <span className="mt-1 flex items-center gap-1 text-[10px] text-[#6B4A57]">
            {message.time} <CheckCheck className="size-3.5 text-[#B0004C]" />
          </span>
        </div>
        <span className="mt-1 grid size-[26px] shrink-0 place-items-center rounded-full bg-[#8A0E3C] text-white">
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
          <div className="w-fit rounded-2xl bg-[#F7EFEA] px-3.5 py-2 text-sm leading-[1.45] break-words whitespace-pre-wrap text-[#1F0A12]">
            <RichText text={message.text} />
          </div>
          <div className="mt-1 flex items-center gap-2 text-[10px] text-[#6B4A57]">
            <span>{message.time}</span>
            {message.fromApi && onVote && [[true, ThumbsUp, 'Helpful'], [false, ThumbsDown, 'Not helpful']].map(([value, Icon, label]) => (
              <button key={label} type="button" aria-label={label} title={label} aria-pressed={message.vote === value}
                onClick={() => onVote(message, value)}
                className={`cursor-pointer rounded-full p-1 ${message.vote === value ? 'bg-[#B8004C] text-white' : 'hover:bg-[#F7EFEA]'}`}>
                <Icon className="size-3.5" />
              </button>
            ))}
          </div>
        </div>
      </div>
      {message.products?.length > 0 && (
        <div className="ml-[52px] flex snap-x gap-2 overflow-x-auto pb-2 [scrollbar-width:thin]">
          {message.products.map((p) => <ProductCard key={p.product_url} product={p} />)}
        </div>
      )}
      {message.collections?.length > 0 && <CollectionLinks collections={message.collections} />}
      {message.stores?.length > 0 && (
        <div className="ml-[52px] flex snap-x gap-2 overflow-x-auto pb-2 [scrollbar-width:thin]">
          {message.stores.map((s) => <StoreCard key={s.city} store={s} />)}
        </div>
      )}
    </div>
  )
}

export default function App() {
  const [saved] = useState(loadSaved)
  const [open, setOpen] = useState(() => (EMBED ? Boolean(saved?.open) : true))
  const [messages, setMessages] = useState(() => saved?.messages ?? [welcome()])
  const [input, setInput] = useState('')
  const [lang, setLang] = useState(() => saved?.lang ?? null)
  const [loading, setLoading] = useState(false)
  const sessionId = useRef(saved?.session ?? newSessionId())
  const scrollRef = useRef(null)
  const fileRef = useRef(null)
  const [dragging, setDragging] = useState(false)
  const [pending, setPending] = useState(null) // photo waiting for the Send button

  useEffect(() => {
    try {
      localStorage.setItem(SAVE_KEY, JSON.stringify({
        at: Date.now(), open, lang, session: sessionId.current,
        messages: messages.slice(-30).map((m) => ({ ...m, image: undefined })),
      }))
    } catch { /* storage blocked: the chat just starts fresh */ }
  }, [messages, open, lang])

  // Tell the Shopify page to resize the iframe.
  useEffect(() => {
    if (EMBED) window.parent.postMessage({ type: 'kc-chat', open }, '*')
  }, [open])

  // Bring the newest user message to the top, so long replies are read from the start.
  useEffect(() => {
    const box = scrollRef.current
    if (!box || messages.length < 2) return
    const last = box.querySelector('[data-last-user]')
    if (last) box.scrollTo({ top: last.offsetTop - 12, behavior: 'smooth' })
  }, [messages, loading, open])

  async function send(text, action) {
    const message = text.trim()
    if (!message || loading) return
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
      if (session !== sessionId.current) return // chat was closed meanwhile
      add({
        role: 'bot', text: data.reply, products: data.products, chips: data.quick_replies,
        collections: data.collections, stores: data.stores, fromApi: true,
      })
    } catch {
      if (session !== sessionId.current) return
      add({ role: 'bot', text: 'Sorry, I could not connect. Please try again, or WhatsApp us on +91 94882 02320.' })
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
    if (!pending || loading) return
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
      if (session !== sessionId.current) return // chat was closed meanwhile
      add({
        role: 'bot', text: data.reply, products: data.products, chips: data.quick_replies,
        collections: data.collections, stores: data.stores, fromApi: true,
      })
    } catch {
      if (session !== sessionId.current) return
      add({ role: 'bot', text: 'Sorry, I could not read that photo. Please try another one, or WhatsApp us on +91 94882 02320.' })
    } finally {
      if (session === sessionId.current) setLoading(false)
    }
  }

  // Picking a language is handled here, so it costs no AI call.
  function chooseLanguage({ code, label, ready }) {
    setLang(code)
    setMessages((all) => [...all,
      { id: newSessionId(), time: now(), role: 'user', text: label },
      { id: newSessionId(), time: now(), role: 'bot', text: ready },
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
    }).catch(() => {}) // a lost vote must not disturb the chat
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
    setMessages([welcome()])
    setLang(null)
    setInput('')
    removePending()
    setLoading(false)
    setOpen(false)
  }

  const chips = !loading ? messages.at(-1).chips : null
  const lastUserId = messages.findLast((m) => m.role === 'user')?.id

  return (
    <main className={`min-h-dvh font-sans ${EMBED ? '' : 'bg-[#FDF8F5]'}`}>
      {!EMBED && <div className="h-9 bg-[#F8EFEB]" />}
      {!EMBED && <div className="h-[11px] bg-[#E91E63]" />}

      {open && (
        <section aria-label="Customer Support chat"
          onPaste={handlePaste} onDragOver={handleDragOver} onDragLeave={handleDragLeave} onDrop={handleDrop}
          className={`fixed flex flex-col overflow-hidden rounded-[22px] bg-[#FDF8F5] shadow-[0_10px_40px_rgba(120,0,50,0.18)] ${EMBED
            ? 'inset-x-2 top-2 bottom-[74px]'
            : 'right-3 bottom-[84px] h-[586px] max-h-[calc(100dvh-96px)] w-[400px] max-w-[calc(100vw-24px)] sm:right-[59px] sm:bottom-[79px]'}`}>
          {dragging && (
            <div className="pointer-events-none absolute inset-2 z-10 flex flex-col items-center justify-center gap-2 rounded-[18px] border-2 border-dashed border-[#B8004C] bg-[#FDF8F5]/95 text-[#8A0E3C]">
              <ImagePlus className="size-9" />
              <p className="text-sm font-semibold">Drop your photo here</p>
            </div>
          )}

          <header className="relative flex h-[74px] shrink-0 items-center gap-2.5 overflow-hidden bg-gradient-to-br from-[#B8004C] to-[#780032] px-5 text-white">
            <TempleOverlay />
            <div className="relative grid size-[46px] shrink-0 place-items-center rounded-full bg-gradient-to-br from-[#D5105F] to-[#A00040] shadow-md">
              <span className="font-serif text-2xl font-bold tracking-[-4px] text-[#FFC93C]">
                K<span className="relative top-1">C</span>&nbsp;
              </span>
            </div>
            <div className="h-9 w-px bg-white/25" />
            <div className="relative min-w-0">
              <h1 className="font-serif text-lg leading-tight font-bold">Customer Support</h1>
              <p className="text-[11px] text-white/90">Ask us anything, we're here to help!</p>
            </div>
            <div className="absolute top-3 right-4 flex gap-3">
              <button type="button" aria-label="Minimize chat" onClick={() => setOpen(false)} className="cursor-pointer"><Minus className="size-5" /></button>
              <button type="button" aria-label="Close chat" onClick={closeChat} className="cursor-pointer"><X className="size-5" /></button>
            </div>
          </header>

          <div ref={scrollRef} aria-live="polite" className="relative flex-1 space-y-3 overflow-y-auto px-4 pt-5 pb-2 [scrollbar-width:thin]">
            <Message message={messages[0]} />
            {!lang && (
              <div className="ml-[52px] flex flex-wrap gap-1.5">
                {LANGUAGES.map((option) => (
                  <button key={option.code} type="button" disabled={loading} onClick={() => chooseLanguage(option)}
                    className="cursor-pointer rounded-full border border-[#B8004C] bg-white px-3 py-1.5 text-xs font-semibold text-[#8A0E3C] hover:bg-[#FAF3EE]">
                    {option.label}
                  </button>
                ))}
              </div>
            )}
            {/* Shown after a language is picked (or the customer just starts typing). */}
            {!lang && !messages.some((m) => m.role === 'user') ? null : (
              <QuickLinks disabled={loading} lang={lang}
                onSelect={(message, action) => (action === 'photo' ? fileRef.current?.click() : send(message, action))} />
            )}
            {messages.slice(1).map((m) => (
              <div key={m.id} data-last-user={m.id === lastUserId ? '' : undefined}>
                <Message message={m} onVote={vote} />
              </div>
            ))}
            {loading && (
              <div className="flex gap-3" role="status" aria-label="Assistant is typing">
                <BotAvatar />
                <div className="flex items-center gap-1 rounded-2xl bg-[#F7EFEA] px-4 py-3">
                  {[0, 150, 300].map((d) => (
                    <span key={d} className="size-1.5 animate-bounce rounded-full bg-[#B0004C]" style={{ animationDelay: `${d}ms` }} />
                  ))}
                </div>
              </div>
            )}
            {chips?.length > 0 && (
              <div className="ml-[52px] flex flex-wrap gap-1.5">
                {chips.map((chip) => (
                  <button key={chip} type="button" onClick={() => send(chip)}
                    className="cursor-pointer rounded-full border border-[#E3B9B9] bg-white px-3 py-1.5 text-xs font-medium text-[#8A0E3C] hover:border-[#B8004C] hover:bg-[#FAF3EE]">
                    {chip}
                  </button>
                ))}
              </div>
            )}
          </div>

          {pending && (
            <div className="mx-3 mb-2 flex shrink-0 items-center gap-3 rounded-2xl border border-[#E3B9B9] bg-white p-2">
              <img src={pending.url} alt="Selected photo" className="size-14 rounded-lg object-cover" />
              <p className="flex-1 text-xs text-[#5C3A48]">Photo attached. Add a message or just press send.</p>
              <button type="button" aria-label="Remove photo" onClick={removePending} className="cursor-pointer text-[#8A0E3C]">
                <X className="size-4" />
              </button>
            </div>
          )}

          <form onSubmit={(e) => { e.preventDefault(); pending ? sendImage() : send(input) }}
            className="mx-3 flex h-[45px] shrink-0 items-center gap-3 rounded-full border border-[#E3B9B9] bg-[#FFFAF8] pr-1 pl-4 focus-within:border-[#B8004C]">
            <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={handlePick} />
            <button type="button" disabled={loading} onClick={() => fileRef.current?.click()}
              title="Upload a product photo" aria-label="Upload a product photo"
              className="cursor-pointer text-[#5C1A35] disabled:opacity-50">
              <ImagePlus className="size-[19px]" />
            </button>
            <input value={input} onChange={(e) => setInput(e.target.value)} maxLength={1000}
              placeholder={pending ? 'Ask about this photo (optional)' : 'Type or paste a photo...'} aria-label="Type your message"
              className="min-w-0 flex-1 bg-transparent text-sm text-[#1F0A12] outline-none placeholder:text-[#8F6B78]" />
            <button type="submit" aria-label="Send message" disabled={loading}
              className="grid size-[37px] shrink-0 cursor-pointer place-items-center rounded-full bg-[#E3005F] text-white hover:bg-[#B8004C] disabled:opacity-60">
              <svg viewBox="0 0 24 24" className="size-5 fill-current" aria-hidden="true">
                <path d="M21.500 3 2.500 10.800l6 2.400L18 6.500l-7.500 8.300v5.700l3.200-3.800 4.300 1.800z" />
              </svg>
            </button>
          </form>

          <footer className="flex h-10 shrink-0 items-center gap-2 px-10 text-[10px] text-[#5C3A48]">
            <span className="h-px flex-1 bg-[#EAD3CF]" />
            <ShieldCheck className="size-4 fill-[#2FA83C] text-white" />
            Powered by AI • 24/7 Support
            <span className="h-px flex-1 bg-[#EAD3CF]" />
          </footer>
        </section>
      )}

      <button type="button" aria-label={open ? 'Minimize chat' : 'Open chat'} onClick={() => setOpen(!open)}
        className={`fixed grid size-[54px] cursor-pointer place-items-center rounded-full border-2 border-white bg-gradient-to-br from-[#EC1A6E] to-[#B8004C] text-white shadow-[0_6px_22px_rgba(232,25,100,0.45)] transition hover:scale-105 ${EMBED ? 'right-[11px] bottom-[11px]' : 'right-[18px] bottom-[28px]'}`}>
        <MessageCircleMore className="size-7" />
        <span className="absolute right-0 bottom-0.5 size-3 rounded-full border-2 border-white bg-[#4CB528]" />
      </button>
    </main>
  )
}