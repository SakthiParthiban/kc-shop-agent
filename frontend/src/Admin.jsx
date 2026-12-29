import { useCallback, useEffect, useState } from 'react'
import { BarChart3, Bot, LogOut, MessagesSquare, Phone, ShoppingBag, ThumbsDown, Activity, Mail, Lock, Eye, EyeOff, IndianRupee } from 'lucide-react'

const BASE = import.meta.env.DEV ? 'http://localhost:8000/api' : '/api'
const card = 'rounded-xl border border-[#ecd9e2] bg-white p-4 break-words'
const btn = 'rounded-lg bg-[#CF0470] px-4 py-2 text-sm font-semibold text-white disabled:opacity-40'
const field = 'w-full rounded-lg border border-[#ecd9e2] bg-white px-3 py-2 text-sm'
const when = (d) => new Date(d).toLocaleString('en-IN')

async function request(path, token, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw Object.assign(new Error(body.detail || `Error ${res.status}`), { status: res.status })
  }
  return res
}

function useData(api, path) {
  const [state, setState] = useState({})
  const load = useCallback(() => {
    api(path).then((r) => r.json())
      .then((data) => setState({ path, data }))
      .catch((e) => setState({ path, error: e.message }))
  }, [api, path])
  useEffect(load, [load])
  return { ...(state.path === path ? state : {}), reload: load }
}

const Status = ({ error }) => <div className={card}>{error || 'Loading…'}</div>
const Empty = () => <div className={card}>No data yet</div>

function Bars({ title, rows }) {
  const max = Math.max(1, ...rows.map((r) => r[1]))
  return (
    <div className={card}>
      <h3 className="mb-3 font-semibold">{title}</h3>
      {!rows.length && <p className="text-sm text-stone-500">No data yet</p>}
      {rows.map(([name, count]) => (
        <div key={name} className="mb-2 text-sm">
          <div className="flex justify-between gap-2"><span>{name}</span><b>{count}</b></div>
          <div className="h-1.5 rounded bg-[#CF0470]" style={{ width: `${(count / max) * 100}%` }} />
        </div>
      ))}
    </div>
  )
}

function Stats({ api, demand }) {
  const [days, setDays] = useState(30)
  const { data: s, error } = useData(api, `/admin/stats?days=${days}`)
  if (!s) return <Status error={error} />
  const votes = s.up + s.down
  return (
    <div className="space-y-4">
      <select className={`${field} !w-auto`} value={days} onChange={(e) => setDays(+e.target.value)}>
        {[7, 30, 90, 365].map((d) => <option key={d} value={d}>Last {d} days</option>)}
      </select>
      {demand ? (
        <>
          <div className="grid gap-3 md:grid-cols-2">
            {Object.entries(s.terms).map(([name, rows]) => <Bars key={name} title={name} rows={rows} />)}
            <Bars title="Most recommended products" rows={s.top} />
            <Bars title="Categories searched" rows={s.categories} />
            <Bars title="Budgets asked" rows={s.budgets} />
            <Bars title={`Photo search matches (${s.photos} searches)`} rows={s.photo_top} />
            <Bars title="Most clicked products" rows={s.clicked} />
          </div>
          <p className="text-xs text-stone-500">Counts English keywords only. Tamil-script words are not counted.</p>
        </>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
            {[['Conversations', s.conversations], ['Messages', s.messages], ['Products recommended', s.recommended],
              ['Leads', s.leads], ['Helpful votes', votes ? `${Math.round((s.up / votes) * 100)}%` : '–'],
              ['Failed replies', s.failed], ['Chats that opened WhatsApp', s.whatsapp]].map(([label, value]) => (
              <div key={label} className={card}>
                <p className="text-xs text-stone-500">{label}</p>
                <p className="text-3xl font-bold text-[#CF0470]">{value}</p>
              </div>
            ))}
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <Bars title="Messages per day" rows={s.daily} />
            <Bars title="Languages" rows={s.languages} />
          </div>
          
        </>
      )}
    </div>
  )
}

function Sales({ api, open }) {
  const [days, setDays] = useState(30)
  const { data, error } = useData(api, `/admin/sales?days=${days}`)
  if (!data) return <Status error={error} />
  return (
    <div className="space-y-4">
      <select className={`${field} !w-auto`} value={days} onChange={(e) => setDays(+e.target.value)}>
        {[7, 30, 90, 365].map((d) => <option key={d} value={d}>Last {d} days</option>)}
      </select>
      <div className="grid gap-3 md:grid-cols-3">
        {[['Product clicks', data.clicks], ['Orders with suggested products', data.orders],
          ['Suggested product sales', `₹${Math.round(data.revenue).toLocaleString('en-IN')}`]].map(([label, value]) => (
          <div key={label} className={card}>
            <p className="text-xs text-stone-500">{label}</p>
            <p className="text-3xl font-bold text-[#CF0470]">{value}</p>
          </div>
        ))}
      </div>
      <Bars title="Bought after AI suggestion" rows={data.bought} />
      {data.recent.map((o) => (
        <button key={o._id} className={`${card} block w-full text-left text-sm`} onClick={() => open(o.session_id)}>
          <b>{o.name}</b> · ₹{o.amount} · {when(o.at)}
          {o.items.filter((i) => i.suggested).map((i, n) => <p key={n}>{i.title} × {i.qty}</p>)}
        </button>
      ))}
    </div>
  )
}

function Chat({ api, id, back }) {
  const { data, error } = useData(api, `/admin/conversations/${encodeURIComponent(id)}`)
  return (
    <div className="space-y-3">
      <button className={btn} onClick={back}>Back</button>
      {!data ? <Status error={error} /> : data.messages.map((m, i) => (
        <div key={i} className={card}>
          <p className="text-xs text-stone-500">{when(m.at)} · {m.ms} ms{m.failed && ' · failed'}</p>
          <p className="mt-2 text-sm"><b>Customer:</b> {m.user || '(photo)'}</p>
          <p className="mt-2 whitespace-pre-wrap text-sm"><b>Agent:</b> {m.reply}</p>
          {m.products.map((p, n) => <p key={n} className="text-xs text-[#CF0470]">{p.title} · ₹{p.price}</p>)}
        </div>
      ))}
    </div>
  )
}

function Conversations({ api, open }) {
  const [q, setQ] = useState('')
  const [page, setPage] = useState(0)
  const { data, error } = useData(api, `/admin/conversations?page=${page}&q=${encodeURIComponent(q)}`)
  const download = async () => {
    const url = URL.createObjectURL(await (await api('/admin/export')).blob())
    Object.assign(document.createElement('a'), { href: url, download: 'kc-conversations.csv' }).click()
  }
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <input className={field} placeholder="Search session or message" value={q}
          onChange={(e) => { setQ(e.target.value); setPage(0) }} />
        <button className={btn} onClick={download}>Export</button>
      </div>
      {!data ? <Status error={error} /> : !data.length ? <Empty /> : data.map((c) => (
        <button key={c.id} className={`${card} block w-full text-left`} onClick={() => open(c.id)}>
          <b className="text-sm">{c.first || '(photo)'}</b>
          <p className="text-xs text-stone-500">{when(c.updated)} · {c.lang} · {c.count} messages · {c.id}</p>
        </button>
      ))}
      <div className="flex gap-2">
        <button className={btn} disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
        <button className={btn} disabled={data?.length !== 25} onClick={() => setPage(page + 1)}>Next</button>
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
      <select className={`${field} !w-auto`} value={filter} onChange={(e) => setFilter(e.target.value)}>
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

function Leads({ api }) {
  const { data, error, reload } = useData(api, '/admin/leads')
  if (!data) return <Status error={error} />
  if (!data.length) return <Empty />
  const done = (id) => api(`/admin/leads/${id}/contacted`, { method: 'POST' }).then(reload)
  return (
    <div className="space-y-3">
      {data.map((l) => (
        <div key={l._id} className={`${card} flex flex-wrap items-center justify-between gap-2 text-sm`}>
          <div>
            <b>{l.name}</b> · <a className="underline" href={`tel:${l.phone}`}>{l.phone}</a>
            <p>{l.interest}</p>
            <p className="text-xs text-stone-500">{when(l.created_at)} · {l.status || 'new'}</p>
          </div>
          {l.status !== 'contacted' && <button className={btn} onClick={() => done(l._id)}>Mark contacted</button>}
        </div>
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
  const [session] = useState(() => `admin-test-${crypto.randomUUID()}`)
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
        <p className="whitespace-pre-wrap text-sm">{answer}</p>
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
        {[['MongoDB', data.mongodb], ['Gemini key', data.gemini_key], ['Lead webhook', data.lead_webhook]].map(([name, ok]) => (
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
  ['Sales', IndianRupee], ['Leads', Phone], ['Feedback', ThumbsDown], ['Agent', Bot, true], ['System', Activity, true],
]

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
      .catch((err) => { setError(typeof err.message === 'string' ? err.message : 'Login failed'); setBusy(false) })
  }
  const input = 'w-full rounded-xl border border-[#ecd9e2] bg-white py-3 pl-11 pr-11 text-sm outline-none focus:border-[#CF0470] focus:ring-4 focus:ring-[#CF0470]/10'
  const icon = 'pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-[#CF0470]'
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <aside className="hidden flex-col justify-between bg-gradient-to-br from-[#CF0470] to-[#7d0244] p-12 text-white lg:flex">
        <p className="text-lg font-bold">K.Chinnadurai &amp; Co</p>
        <div>
          <p className="text-4xl font-bold leading-tight">AI Commerce<br />Admin</p>
          <p className="mt-4 max-w-sm text-white/80">Conversations, product demand and customer leads in one place.</p>
        </div>
        <p className="text-sm text-white/70">Silk · Textile · Gold</p>
      </aside>
      <main className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-5 rounded-2xl border border-[#ecd9e2] bg-white p-8 shadow-xl shadow-[#CF0470]/5">
          <div>
            <div className="mb-4 grid h-12 w-12 place-items-center rounded-full bg-[#CF0470] font-bold text-white">KC</div>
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
                className="absolute right-4 top-1/2 -translate-y-1/2 text-stone-500">
                {show ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </span>
          </label>
          {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <button disabled={busy} className="w-full rounded-full bg-[#CF0470] py-3 font-semibold text-white hover:bg-[#a8035b] disabled:opacity-60">
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </main>
    </div>
  )
}

export default function Admin() {
  const [auth, setAuth] = useState(() => JSON.parse(sessionStorage.getItem('kc-admin') || 'null'))
  const [page, setPage] = useState('Overview')
  const [chat, setChat] = useState(null)

  const login = (value) => {
    if (value) sessionStorage.setItem('kc-admin', JSON.stringify(value))
    else sessionStorage.removeItem('kc-admin')
    setAuth(value)
  }
  const token = auth?.token
  const api = useCallback((path, options) => request(path, token, options).catch((e) => {
    if (e.status === 401) { sessionStorage.removeItem('kc-admin'); setAuth(null) }
    throw e
  }), [token])

  const view = chat ? <Chat api={api} id={chat} back={() => setChat(null)} /> : {
    Overview: <Stats key="o" api={api} />,
    'Product demand': <Stats key="d" api={api} demand />,
    Conversations: <Conversations api={api} open={setChat} />,
    Sales: <Sales api={api} open={setChat} />,
    Leads: <Leads api={api} />,
    Feedback: <Feedback api={api} open={setChat} />,
    Agent: <Agent api={api} />,
    System: <System api={api} />,
  }[page]

  return (
    <div className="min-h-screen bg-[#F8F5F1] font-sans text-stone-900">
      {!auth ? <Login onLogin={login} /> : (
        <div className="md:flex">
          <nav className="flex flex-wrap gap-1 bg-[#8f024e] p-3 text-white md:min-h-screen md:w-56 md:flex-col md:flex-nowrap">
            <p className="w-full p-2 font-bold text-white">KC AI Admin</p>
            {PAGES.filter(([, , techOnly]) => !techOnly || auth.role === 'tech').map(([name, Icon]) => (
              <button key={name} onClick={() => { setPage(name); setChat(null) }}
                className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm ${page === name ? 'bg-white/15' : ''}`}>
                <Icon size={16} />{name}
              </button>
            ))}
            <button onClick={() => login(null)} className="flex items-center gap-2 px-3 py-2 text-sm"><LogOut size={16} />Logout</button>
          </nav>
          <main className="mx-auto w-full max-w-5xl p-4">
            <h1 className="mb-4 text-2xl font-bold text-[#8f024e]">{chat ? 'Conversation' : page}</h1>
            {view}
          </main>
        </div>
      )}
    </div>
  )
}