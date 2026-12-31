import { useCallback, useEffect, useState } from 'react'
import { Menu, X, BarChart3, Bot, LogOut, MessagesSquare, ShoppingBag, ThumbsUp, Activity, Download, ExternalLink, ArrowUpRight, MapPin, Mail, Lock, Eye, EyeOff, IndianRupee } from 'lucide-react'
import { Message } from './App.jsx'

const BASE = import.meta.env.DEV ? 'http://localhost:8000/api' : '/api'
const card = 'rounded-2xl bg-white p-4 break-words ring-1 ring-black/[.04] shadow-[0_8px_30px_rgba(20,0,10,.05)]'
const btn = 'rounded-lg bg-[#CF0470] px-4 py-2 text-sm font-semibold text-white hover:bg-[#a8035b] disabled:opacity-40'
const field = 'w-full rounded-lg border border-black/10 bg-white px-3.5 py-2.5 text-sm outline-none focus:border-[#CF0470] focus:ring-2 focus:ring-[#CF0470]/15'
const num = (n) => Number(n || 0).toLocaleString('en-IN')
const LANG = { en: 'English', ta: 'Tamil', tanglish: 'Tanglish', hi: 'Hindi', te: 'Telugu', ml: 'Malayalam' }
const when = (d) => new Date(d).toLocaleString('en-IN')
const dayName = (d) => new Date(2000, Number(d.slice(0, 2)) - 1, Number(d.slice(3))).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })

async function request(path, token, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw Object.assign(new Error(typeof body.detail === 'string' ? body.detail : `Error ${res.status}`), { status: res.status })
  }
  return res
}

async function exportChats(api) {
  try {
    const url = URL.createObjectURL(await (await api('/admin/export')).blob())
    Object.assign(document.createElement('a'), { href: url, download: 'kc-conversations.csv' }).click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch (e) {
    window.alert(`Export failed: ${e.message}`)
  }
}

function useData(api, path) {
  const [state, setState] = useState({})
  useEffect(() => {
    let current = true // ignore a slow reply for an older page or filter
    api(path).then((r) => r.json())
      .then((data) => current && setState({ path, data }))
      .catch((e) => current && setState({ path, error: e.message }))
    return () => { current = false }
  }, [api, path])
  return state.path === path ? state : {}
}

const Status = ({ error }) => <div className={card}>{error || 'Loading…'}</div>
const Empty = () => <div className={card}>No data yet</div>

const Title = ({ children, action }) => (
  <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
    <h3 className="text-[15px] font-semibold tracking-tight">{children}</h3>{action}
  </div>
)

function Segmented({ value, options, onChange }) {
  return (
    <div className="flex flex-wrap gap-2 text-xs font-medium">
      {options.map(([key, label]) => (
        <button key={key} onClick={() => onChange(key)}
          className={`rounded-lg px-4 py-2 ${value === key ? 'bg-[#17131a] text-white' : 'bg-stone-100 text-stone-600 hover:bg-stone-200'}`}>{label}</button>
      ))}
    </div>
  )
}

const Photo = ({ p, className }) => p?.image
  ? <img src={p.image} alt="" loading="lazy" className={`object-cover object-top ${className}`} />
  : <span className={`grid place-items-center bg-stone-100 text-stone-400 ${className}`}><ShoppingBag size={16} /></span>

const Meter = ({ value, max }) => (
  <div className="mt-2 h-1 rounded-full bg-black/[.07]">
    <div className="h-full rounded-full bg-[#CF0470]" style={{ width: `${(value / max) * 100}%` }} />
  </div>
)

function Bars({ title, rows }) {
  const max = Math.max(1, ...rows.map((r) => r[1]))
  return (
    <div className={card}>
      <Title>{title}</Title>
      {!rows.length && <p className="text-sm text-stone-500">No data yet</p>}
      <div className="space-y-1.5">
        {rows.map(([name, count]) => (
          <div key={name} className="relative flex justify-between gap-3 overflow-hidden rounded-lg px-3 py-2 text-sm">
            <span className="absolute inset-y-0 left-0 rounded-lg bg-[#FCE8F2]" style={{ width: `${(count / max) * 100}%` }} />
            <span className="relative min-w-0">{name}</span><b className="relative">{num(count)}</b>
          </div>
        ))}
      </div>
    </div>
  )
}

function Trend({ chats, messages }) {
  const [mode, setMode] = useState('chats')
  const rows = mode === 'chats' ? chats : messages
  const max = Math.max(1, ...rows.map((r) => r[1]))
  return (
    <div className={`${card} min-w-0`}>
      <Title action={<Segmented value={mode} onChange={setMode} options={[['chats', 'Conversations'], ['messages', 'Messages']]} />}>
        {mode === 'chats' ? 'Conversations' : 'Messages'} per day
      </Title>
      {!rows.length && <p className="text-sm text-stone-500">No data yet</p>}
      <div className="flex h-72 gap-3 overflow-x-auto">
        {rows.map(([d, n]) => (
          <div key={d} className="flex h-full min-w-11 flex-1 flex-col items-center">
            <div className="flex w-full flex-1 flex-col items-center justify-end pt-2">
              <span className="mb-2 text-xs font-medium">{num(n)}</span>
              <div className={`w-full max-w-10 rounded-full ${n === max ? 'bg-gradient-to-b from-[#EC2A8B] to-[#A3035A]' : 'bg-[#F4DCE7]'}`}
                style={{ height: `${(n / max) * 85}%`, minHeight: 10 }} />
            </div>
            <span className="mt-2 text-[11px] whitespace-nowrap text-stone-500">{dayName(d)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function Kpi({ label, value, note, hero }) {
  return (
    <div className={hero ? 'rounded-2xl bg-gradient-to-br from-[#EC2A8B] to-[#A3035A] p-4 text-white shadow-lg shadow-[#CF0470]/25' : card}>
      <p className={`text-xs ${hero ? 'text-white/85' : 'text-stone-500'}`}>{label}</p>
      <p className="mt-1 text-2xl font-bold tracking-tight break-words sm:text-4xl">{value}</p>
      {note && <p className={`mt-1 text-xs ${hero ? 'text-white/75' : 'text-stone-500'}`}>{note}</p>}
    </div>
  )
}

function Overview({ api, days, go, open }) {
  const { data: s, error } = useData(api, `/admin/stats?days=${days}`)
  const { data: sales } = useData(api, `/admin/sales?days=${days}`)
  const { data: recent } = useData(api, '/admin/conversations?page=0&q=')
  if (!s) return <Status error={error} />
  const votes = s.up + s.down
  const messages = s.daily.reduce((sum, r) => sum + r[1], 0)
  const langTotal = Math.max(1, s.languages.reduce((sum, r) => sum + r[1], 0))
  const per = (n) => (s.conversations ? (n / s.conversations).toFixed(1) : '0')
  const link = (to) => <button className="text-xs font-semibold text-[#CF0470]" onClick={() => go(to)}>View all</button>
  const top = s.languages.reduce((a, b) => (b[1] > a[1] ? b : a), ['', 0])
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi hero label="Conversations" value={num(s.conversations)} />
        <Kpi label="Messages" value={num(messages)} />
        <Kpi label="Products recommended" value={num(s.recommended)} />
        <Kpi label="Helpful votes" value={votes ? `${Math.round((s.up / votes) * 100)}%` : '–'} note={`${s.up} helpful, ${s.down} not helpful`} />
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_254px]">
        <Trend chats={s.daily_chats} messages={s.daily} />
        <div className={card}>
          <Title>Languages</Title>
          {s.languages.map(([l, n]) => (
            <div key={l} className={`mb-2 rounded-lg p-2.5 text-sm ${l === top[0] ? 'bg-[#FBE3EE]' : 'bg-stone-50'}`}>
              <div className="flex justify-between"><span>{LANG[l] || l}</span><b>{num(n)}</b></div>
              <Meter value={n} max={langTotal} />
            </div>
          ))}
          {top[0] && <p className="text-xs text-stone-500">{LANG[top[0]] || top[0]} is {Math.round((top[1] / langTotal) * 100)}% of conversations.</p>}
        </div>
      </div>
      <div className={`${card} grid grid-cols-2 gap-4 md:grid-cols-4`}>
        {[['Messages per conversation', per(messages)], ['Products per conversation', per(s.recommended)],
        ['Opened WhatsApp', num(s.whatsapp)], ['Failed replies', num(s.failed)]].map(([label, value]) => (
          <div key={label}><p className="text-xs text-stone-500">{label}</p><p className="text-xl font-bold">{value}</p></div>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Kpi label="Product clicks" value={sales ? num(sales.clicks) : '…'} />
        <Kpi label="Sales from chat" value={sales ? `₹${num(Math.round(sales.revenue))}` : '…'} note={sales ? `${num(sales.orders)} orders` : ''} />
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <div className={`${card} min-w-0`}>
          <Title action={link('Conversations')}>Recent conversations</Title>
          {(recent || []).slice(0, 6).map((c) => (
            <button key={c.id} onClick={() => open(c.id)} className="flex w-full items-center gap-3 rounded-lg px-2 py-2.5 text-left hover:bg-stone-50">
              <span className="min-w-0 flex-1"><b className="block truncate text-sm">{c.first || 'Photo search'}</b>
                <span className="text-xs text-stone-500">{when(c.updated)}, {c.count} messages</span></span>
              <ArrowUpRight size={15} className="shrink-0 text-stone-400" />
            </button>
          ))}
        </div>
        <div className={`${card} min-w-0`}>
          <Title action={link('Product demand')}>Most clicked</Title>
          {!s.clicked.length && <p className="text-sm text-stone-500">No clicks yet</p>}
          {s.clicked.slice(0, 5).map(([name, n]) => {
            const p = s.products[name]
            return (
              <a key={name} href={p?.url} target="_blank" rel="noreferrer" className="mb-3 flex items-center gap-3 text-sm">
                <Photo p={p} className="h-14 w-11 shrink-0 rounded-lg" />
                <span className="line-clamp-2 min-w-0 flex-1">{(p?.title || name).split('|').slice(0, 2).join(',')}</span><b>{n}</b>
              </a>
            )
          })}
        </div>
      </div>
    </div>
  )
}

function Demand({ api, days }) {
  const { data: s, error } = useData(api, `/admin/stats?days=${days}`)
  const [tab, setTab] = useState('top')
  const [group, setGroup] = useState('Category')
  const [picked, setPicked] = useState(null)
  if (!s) return <Status error={error} />
  const rows = s[tab]
  const max = Math.max(1, ...rows.map((r) => r[1]))
  const groups = { Category: s.categories, ...s.terms, Budget: s.budgets }
  const list = groups[group] || []
  const groupMax = Math.max(1, ...list.map((r) => r[1]))
  const current = rows.find((r) => r[0] === picked)?.[0] ?? rows[0]?.[0]
  const title = (name) => (s.products[name]?.title || name).split('|').slice(0, 2).join(',')
  const count = (key) => s[key].find((r) => r[0] === current)?.[1]
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
      <div className={`${card} min-w-0`}>
        <div className="mb-3">
          <Segmented value={tab} onChange={setTab} options={[['top', 'Recommended'], ['clicked', 'Clicked'], ['photo_top', `Photo search (${s.photos})`]]} />
        </div>
        {!rows.length && <p className="text-sm text-stone-500">No data yet</p>}
        {rows.map(([name, n]) => (
          <a key={name} href={s.products[name]?.url} target="_blank" rel="noreferrer"
            onMouseEnter={() => setPicked(name)} onFocus={() => setPicked(name)}
            className={`flex items-center gap-3 rounded-lg p-1.5 ${current === name ? 'bg-[#FBE3EE]' : ''}`}>
            <Photo p={s.products[name]} className="h-14 w-11 shrink-0 rounded-lg" />
            <span className="min-w-0 flex-1"><span className="line-clamp-2 text-sm sm:line-clamp-1">{title(name)}</span><Meter value={n} max={max} /></span>
            <b className="w-9 shrink-0 text-right text-sm">{num(n)}</b>
          </a>
        ))}
        {current && (
          <p className="mt-3 rounded-lg bg-stone-50 px-3 py-2.5 text-xs text-stone-600">
            {title(current)}: recommended {count('top') ?? 'not in top list'}{count('top') != null && ' times'}, clicked {count('clicked') ?? 'not in top list'}{count('clicked') != null && ' times'}.
          </p>
        )}
      </div>
      <div className={card}>
        <div className="mb-3">
          <Segmented value={group} onChange={setGroup} options={Object.keys(groups).map((k) => [k, k])} />
        </div>
        {!list.length && <p className="text-sm text-stone-500">No data yet</p>}
        {list.map(([name, n]) => (
          <div key={name} className="mb-3 text-sm">
            <div className="flex justify-between gap-3"><span>{name}</span><b>{num(n)}</b></div>
            <Meter value={n} max={groupMax} />
          </div>
        ))}
        <p className="text-xs text-stone-500">Colour, fabric and occasion counts read English words only.</p>
      </div>
    </div>
  )
}

// Vercel sends short codes; these turn them into names.
const STATES = Object.fromEntries(('AN:Andaman and Nicobar,AP:Andhra Pradesh,AR:Arunachal Pradesh,AS:Assam,BR:Bihar,CH:Chandigarh,CT:Chhattisgarh,CG:Chhattisgarh,' +
  'DH:Dadra and Nagar Haveli and Daman and Diu,DL:Delhi,GA:Goa,GJ:Gujarat,HR:Haryana,HP:Himachal Pradesh,JK:Jammu and Kashmir,JH:Jharkhand,KA:Karnataka,KL:Kerala,' +
  'LA:Ladakh,LD:Lakshadweep,MP:Madhya Pradesh,MH:Maharashtra,MN:Manipur,ML:Meghalaya,MZ:Mizoram,NL:Nagaland,OR:Odisha,OD:Odisha,PY:Puducherry,PB:Punjab,' +
  'RJ:Rajasthan,SK:Sikkim,TN:Tamil Nadu,TG:Telangana,TS:Telangana,TR:Tripura,UP:Uttar Pradesh,UT:Uttarakhand,UK:Uttarakhand,WB:West Bengal')
  .split(',').map((pair) => pair.split(':')))
const countryNames = new Intl.DisplayNames(['en'], { type: 'region' })
const countryName = (code) => { try { return countryNames.of(code) } catch { return code } }
function areaName(code) { // "IN-TN" -> Tamil Nadu, "MY-14" -> 14, Malaysia
  const [country, state] = code.split('-')
  if (!state) return countryName(country)
  return country === 'IN' ? STATES[state] || state : `${state}, ${countryName(country)}`
}

function Locations({ api, days }) {
  const { data: s, error } = useData(api, `/admin/stats?days=${days}`)
  if (!s) return <Status error={error} />
  return (
    <div className="space-y-4">
      <p className="text-sm text-stone-500">Location known for {num(s.located)} of {num(s.conversations)} conversations. It comes from the internet connection, so the city is approximate.</p>
      <div className="grid items-start gap-4 lg:grid-cols-3">
        <Bars title="Countries" rows={(s.countries || []).map(([code, n]) => [countryName(code), n])} />
        <Bars title="States" rows={(s.states || []).map(([code, n]) => [areaName(code), n])} />
        <Bars title="Cities" rows={(s.cities || []).map(([city, area, n]) => [area ? `${city}, ${areaName(area)}` : city, n])} />
      </div>
    </div>
  )
}

function Sales({ api, open }) {
  const [days, setDays] = useState(30)
  const { data, error } = useData(api, `/admin/sales?days=${days}`)
  if (!data) return <Status error={error} />
  return (
    <div className="space-y-4">
      <select aria-label="Date range" className={`${field} !w-auto`} value={days} onChange={(e) => setDays(Number(e.target.value))}>
        {[7, 30, 90, 365].map((d) => <option key={d} value={d}>Last {d} days</option>)}
      </select>
      <div className="grid gap-3 md:grid-cols-3">
        {[['Product clicks', num(data.clicks)], ['Orders from chat users', num(data.orders)],
        ['Sales from chat users', `₹${num(Math.round(data.revenue))}`]].map(([label, value]) => (
          <div key={label} className={card}>
            <p className="text-xs text-stone-500">{label}</p>
            <p className="text-3xl font-bold text-[#CF0470]">{value}</p>
          </div>
        ))}
      </div>
      <Bars title="Bought by chat users" rows={data.bought} />
      {data.recent.map((o) => (
        <button key={o._id} className={`${card} block w-full text-left text-sm`} onClick={() => open(o.session_id)}>
          <b>{o.name}</b> · ₹{o.amount} · {when(o.at)}
          {o.items.map((i, n) => <p key={n}>{i.title} × {i.qty}</p>)}
        </button>
      ))}
    </div>
  )
}

// Shows each turn with the same components the customer sees in the chat widget.
function Chat({ api, id }) {
  const { data, error } = useData(api, `/admin/conversations/${encodeURIComponent(id)}`)
  if (!data) return <Status error={error} />
  const none = () => {} // read only: buttons do nothing here
  return (
    <div className="mx-auto max-w-[420px] space-y-4">
      {data.messages.map((m, i) => (
        <div key={i} className="space-y-3">
          <p className="text-center text-[11px] text-stone-400">{when(m.at)}{m.failed && ', failed'}</p>
          <Message message={{ role: 'user', image: m.image, text: m.image ? m.user.replace('[Photo]', '').trim() : m.user }} />
          <Message key={i} chips={m.quick_replies} onChip={none} onView={none} lang={m.lang || data.lang}
            message={{
              role: 'bot', text: m.reply, orderForm: !!m.order_check, orderCheck: m.order_check,
              orderPurpose: 'details', collections: m.collections, stores: m.stores, tailoring: m.tailoring,
              // older chats saved only title and price; the rest comes from the catalogue
              products: m.products.map((p) => ({ ...p, image_url: p.image_url || p.image, product_url: p.product_url || p.url })),
            }} />
          {m.order_form && <p className="ml-[52px] text-xs text-stone-500">[Order tracking form shown]</p>}
        </div>
      ))}
    </div>
  )
}

function Conversations({ api, selected, open }) {
  const [q, setQ] = useState('')
  const [page, setPage] = useState(0)
  const { data, error } = useData(api, `/admin/conversations?page=${page}&q=${encodeURIComponent(q)}`)
  return (
    <div className="grid grid-cols-1 gap-4 lg:h-[calc(100vh-9rem)] lg:grid-cols-[320px_minmax(0,1fr)]">
      <div className={`${card} !p-3 flex min-h-0 min-w-0 flex-col gap-2 ${selected ? 'max-lg:hidden' : ''}`}>
        <input className={field} placeholder="Search chats" value={q}
          onChange={(e) => { setQ(e.target.value); setPage(0) }} />
        <div className="min-h-0 flex-1 overflow-y-auto">
          {!data ? <Status error={error} /> : !data.length ? <Empty /> : data.map((c) => (
            <button key={c.id} onClick={() => open(c.id)}
              className={`block w-full rounded-lg px-3 py-2.5 text-left ${selected === c.id ? 'bg-[#FBE7F1]' : 'hover:bg-stone-50'}`}>
              <b className="line-clamp-1 text-sm">{c.first || '[Photo]'}</b>
              <span className="text-xs text-stone-500">{when(c.updated)}, {c.count} messages</span>
            </button>
          ))}
        </div>
        <div className="flex justify-between">
          <button className={btn} disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
          <button className={btn} disabled={data?.length !== 25} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      </div>
      <div className={`${card} min-h-0 min-w-0 overflow-y-auto ${selected ? '' : 'max-lg:hidden'}`}>
        {selected ? (
          <>
            <button className={`${btn} mb-3 lg:hidden`} onClick={() => open(null)}>Back</button>
            <Chat key={selected} api={api} id={selected} />
          </>
        ) : <p className="py-20 text-center text-sm text-stone-500">Choose a chat to read it.</p>}
      </div>
    </div>
  )
}

function Feedback({ api, open }) {
  const { data, error } = useData(api, '/admin/feedback')
  const [filter, setFilter] = useState('all')
  if (!data) return <Status error={error} />
  const rows = data.filter((f) => filter === 'all' || f.helpful === (filter === 'up'))
  return (
    <div className="space-y-3">
      <select aria-label="Votes" className={`${field} !w-auto`} value={filter} onChange={(e) => setFilter(e.target.value)}>
        <option value="all">All votes</option>
        <option value="up">Helpful</option>
        <option value="down">Not helpful</option>
      </select>
      {!rows.length && <Empty />}
      {rows.map((f, i) => (
        <button key={i} className={`${card} block w-full text-left text-sm`} onClick={() => open(f.session_id)}>
          <b>{f.helpful ? '👍' : '👎'} {f.question || '(photo)'}</b>
          <p className="mt-1">{f.reply}</p>
          <p className="text-xs text-stone-500">{when(f.at)}</p>
        </button>
      ))}
    </div>
  )
}

function Agent({ api }) {
  const { data, error } = useData(api, '/admin/config')
  return data ? <AgentForm api={api} initial={data} /> : <Status error={error} />
}

function AgentForm({ api, initial }) {
  const [form, setForm] = useState({ instructions: initial.instructions || '', brand: initial.brand || '', faq: initial.faq || '' })
  const [note, setNote] = useState('')
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [session] = useState(() => `admin-test-${Date.now()}`)
  const save = () => api('/admin/config', { method: 'PUT', body: JSON.stringify(form) })
    .then(() => setNote('Saved. The agent uses it from the next message.'))
    .catch((e) => setNote(e.message))
  const test = () => {
    setAnswer('Thinking…')
    api('/chat', { method: 'POST', body: JSON.stringify({ message: question, session_id: session }) })
      .then((r) => r.json()).then((d) => setAnswer(d.reply)).catch((e) => setAnswer(e.message))
  }
  return (
    <div className="space-y-3">
      {[['instructions', 'Extra instructions', 4000], ['brand', 'Brand knowledge', 4000], ['faq', 'FAQ', 6000]].map(([key, label, max]) => (
        <label key={key} className="block text-sm font-semibold">{label}
          <textarea className={`${field} mt-1 h-32 font-normal`} maxLength={max} value={form[key]}
            onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
        </label>
      ))}
      <button className={btn} onClick={save}>Save</button> <span className="text-sm">{note}</span>
      <div className={`${card} space-y-2`}>
        <b className="text-sm">Test the saved agent</b>
        <input className={field} value={question} maxLength={1000} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask something" />
        <button className={btn} disabled={!question.trim()} onClick={test}>Send test</button>
        <p className="text-sm whitespace-pre-wrap">{answer}</p>
      </div>
    </div>
  )
}

function System({ api }) {
  const { data, error } = useData(api, '/admin/health')
  if (!data) return <Status error={error} />
  return (
    <div className="space-y-3">
      <div className={card}>
        {[['MongoDB', data.mongodb], ['Gemini key', data.gemini_key]].map(([name, ok]) => (
          <p key={name} className="text-sm">{name}: <b>{ok ? 'OK' : 'Not set / down'}</b></p>
        ))}
      </div>
      <h3 className="font-semibold">Recent failed replies</h3>
      {!data.logs.length ? <Empty /> : data.logs.map((l, i) => (
        <div key={i} className={`${card} text-sm`}>{l.status} {l.path}<p className="text-xs text-stone-500">{when(l.at)} · {l.session_id}</p></div>
      ))}
    </div>
  )
}

const PAGES = [
  ['Overview', BarChart3], ['Conversations', MessagesSquare], ['Product demand', ShoppingBag],
  ['Locations', MapPin],
  ['Sales', IndianRupee], ['Feedback', ThumbsUp], ['Agent', Bot, true], ['System', Activity, true],
]

// Green only when the API really answers.
function Live({ api }) {
  const { data, error } = useData(api, '/health')
  return (
    <p className="flex items-center gap-2 border-t border-white/10 px-2 pt-3 pb-1 text-xs text-white/80">
      <span className={`h-2 w-2 rounded-full ${data ? 'bg-green-500' : error ? 'bg-red-500' : 'bg-stone-500'}`} />
      {data ? 'Agent is live' : error ? 'Agent not reachable' : 'Checking…'}
    </p>
  )
}

function Login({ onLogin }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    request('/admin/login', '', { method: 'POST', body: JSON.stringify({ email, password }) })
      .then((r) => r.json()).then(onLogin)
      .catch((err) => { setError(err.message || 'Login failed'); setBusy(false) })
  }
  const input = `${field} py-3 pr-11 pl-11`
  const icon = 'pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-[#CF0470]'
  return (
    <div className="grid min-h-screen bg-[#F3F2F5] lg:grid-cols-2">
      <aside className="hidden flex-col justify-between bg-gradient-to-br from-[#CF0470] to-[#7d0244] p-12 text-white lg:flex">
        <p className="text-lg font-bold">K.Chinnadurai &amp; Co</p>
        <div>
          <p className="text-4xl leading-tight font-bold">AI Commerce<br />Admin</p>
          <p className="mt-4 max-w-sm text-white/80">Conversations, product demand and sales in one place.</p>
        </div>
        <p className="text-sm text-white/70">Silk · Textile · Gold</p>
      </aside>
      <main className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-5 rounded-2xl border border-[#ecd9e2] bg-white p-8 shadow-xl shadow-[#CF0470]/5">
          <div>
            <img src="/logo.ico" alt="" className="mb-4 h-12 w-12 rounded-full" />
            <h1 className="text-2xl font-bold">Welcome back</h1>
            <p className="text-sm text-stone-500">Sign in to your admin account</p>
          </div>
          <label className="block text-sm font-semibold">Email
            <span className="relative mt-1 block">
              <Mail size={18} className={icon} />
              <input type="email" required autoComplete="username" className={input} placeholder="you@example.com"
                value={email} onChange={(e) => setEmail(e.target.value)} />
            </span>
          </label>
          <label className="block text-sm font-semibold">Password
            <span className="relative mt-1 block">
              <Lock size={18} className={icon} />
              <input type={show ? 'text' : 'password'} required autoComplete="current-password" className={input}
                placeholder="Enter password" value={password} onChange={(e) => setPassword(e.target.value)} />
              <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'}
                className="absolute top-1/2 right-4 -translate-y-1/2 text-stone-500">
                {show ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </span>
          </label>
          {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <button disabled={busy} className={`${btn} w-full py-3`}>{busy ? 'Signing in…' : 'Sign in'}</button>
        </form>
      </main>
    </div>
  )
}

export default function Admin() {
  const [auth, setAuth] = useState(() => JSON.parse(sessionStorage.getItem('kc-admin') || 'null'))
  const [page, setPage] = useState(() => sessionStorage.getItem('kc-page') || 'Overview')
  const [chat, setChat] = useState(() => sessionStorage.getItem('kc-chat'))

  useEffect(() => {
    sessionStorage.setItem('kc-page', page)
    if (chat) sessionStorage.setItem('kc-chat', chat)
    else sessionStorage.removeItem('kc-chat')
  }, [page, chat])
  const [days, setDays] = useState(30)
  const [menu, setMenu] = useState(false)

  const login = (value) => {
    if (value) sessionStorage.setItem('kc-admin', JSON.stringify(value))
    else sessionStorage.removeItem('kc-admin')
    setAuth(value)
    setPage('Overview')
    setChat(null)
    setMenu(false)
  }
  const token = auth?.token
  const api = useCallback((path, options) => request(path, token, options).catch((e) => {
    if (e.status === 401) { sessionStorage.removeItem('kc-admin'); setAuth(null) }
    throw e
  }), [token])

  const go = (name) => { setPage(name); setChat(null); setMenu(false); window.scrollTo(0, 0); document.querySelector('main')?.scrollTo(0, 0) }
  const openChat = (id) => { go('Conversations'); setChat(id) }
  const view = {
    Overview: <Overview api={api} days={days} go={go} open={openChat} />,
    'Product demand': <Demand api={api} days={days} />,
    Locations: <Locations api={api} days={days} />,
    Conversations: <Conversations api={api} selected={chat} open={setChat} />,
    Sales: <Sales api={api} open={openChat} />,
    Feedback: <Feedback api={api} open={openChat} />,
    Agent: <Agent api={api} />,
    System: <System api={api} />,
  }[page]
  const subtitle = { Overview: 'Performance of your AI shopping agent.', 'Product demand': 'What shoppers ask for and click on.', Locations: 'Where shoppers chat from.' }[page]
  const pill = 'flex items-center gap-2 rounded-lg bg-white px-3.5 py-2 text-sm font-medium shadow-sm ring-1 ring-black/[.05]'

  return (
    <div className="min-h-screen text-stone-900 antialiased" style={{ fontFamily: "Inter, -apple-system, 'Segoe UI', 'Noto Sans Tamil', sans-serif" }}>
      {!auth ? <Login onLogin={login} /> : (
        <div className="min-h-screen bg-[#17131a] md:flex md:h-screen md:overflow-hidden md:p-2">
          <nav className="sticky top-0 z-20 flex max-h-screen flex-col gap-1 overflow-y-auto bg-[#17131a] p-3 md:top-2 md:h-[calc(100vh-1rem)] md:w-48 md:shrink-0">
            <div className="flex shrink-0 items-center gap-2.5 p-1 md:pb-6">
              <img src="/logo.ico" alt="K. Chinnadurai & Co" className="h-8 w-8 rounded-lg bg-white object-contain" />
              <p className="text-sm font-bold text-white">KC AI Admin</p>
              <button onClick={() => setMenu(!menu)} aria-label={menu ? 'Close menu' : 'Open menu'} aria-expanded={menu}
                className="ml-auto rounded-lg p-2 text-white hover:bg-white/10 md:hidden">
                {menu ? <X size={22} /> : <Menu size={22} />}
              </button>
            </div>
            <div className={`${menu ? 'flex' : 'hidden'} flex-col gap-1 md:flex md:flex-1`}>
              {PAGES.filter(([, , techOnly]) => !techOnly || auth.role === 'tech').map(([name, Icon]) => (
                <button key={name} onClick={() => go(name)}
                  className={`flex shrink-0 items-center gap-3 rounded-xl px-3 py-2.5 text-sm ${page === name ? 'bg-gradient-to-r from-[#E0117A] to-[#A3035A] text-white' : 'text-white/70 hover:bg-white/10'}`}>
                  <Icon size={16} />{name}
                </button>
              ))}
              <button onClick={() => login(null)} className="flex shrink-0 items-center gap-3 px-3 py-2.5 text-sm text-white/60 md:mt-auto"><LogOut size={16} />Logout</button>
              <Live api={api} />
            </div>
          </nav>
          <main className="min-h-[calc(100vh-1rem)] w-full min-w-0 rounded-t-3xl bg-gradient-to-bl from-[#FBE3EF] via-[#F6F5F7] to-[#F6F5F7] p-4 md:overflow-y-auto md:rounded-3xl md:p-5">
            <header className="mb-5 flex flex-wrap items-center gap-2">
              <div className="mr-auto w-full sm:w-auto">
                <h1 className="text-2xl font-bold tracking-tight">{page}</h1>
                <p className="text-sm text-stone-500">{subtitle || 'K. Chinnadurai & Co'}</p>
              </div>
              {['Overview', 'Product demand', 'Locations'].includes(page) && (
                <select aria-label="Date range" className={pill} value={days} onChange={(e) => setDays(Number(e.target.value))}>
                  {[7, 30, 90, 365].map((d) => <option key={d} value={d}>Last {d} days</option>)}
                </select>
              )}
              <a href="https://www.kchinnaduraiandco.com" target="_blank" rel="noreferrer" className={pill}><ExternalLink size={15} />Store</a>
              <button className={pill} onClick={() => exportChats(api)}><Download size={15} />Export chats</button>
            </header>
            {view}
          </main>
        </div>
      )}
    </div>
  )
}