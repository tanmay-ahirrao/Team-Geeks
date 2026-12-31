import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { AnimatePresence, MotionConfig, motion, useMotionValueEvent, useScroll, useTransform } from 'framer-motion'
import { ChevronLeft, ShieldCheck, LogOut, ExternalLink, Volume2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { api, fmt, tok, type User } from './api'
import { LOCALE } from './i18n'
import LanguagePill from './components/LanguagePill'
import BottomNav, { type Tab } from './components/BottomNav'
import AuthSheet from './components/AuthSheet'
import SubmitForm from './components/SubmitForm'
import Timeline, { stageOf, type Hist } from './components/Timeline'
import Reveal from './components/Reveal'

type Item = { reference_no: string; raw_text: string; status: string; locality: string; taluka: string; created_at: string; due_date: string | null }

/* Header + background. Remounted per tab (key) so `home` is constant for its lifetime. */
function Frame({ home, children }: { home: boolean; children: ReactNode }) {
  const { t } = useTranslation()
  const { scrollY } = useScroll()
  const p = useTransform(scrollY, [0, 320], [0, 1])
  const bg = useTransform(p, [0, 1], ['#123B67', '#F6FAFC'])
  const [dark, setDark] = useState(home)
  useMotionValueEvent(p, 'change', v => home && setDark(v < 0.5))
  return (
    <motion.div style={{ background: home ? bg : '#F6FAFC' }} className="min-h-screen">
      <header className="sticky top-0 z-30 safe-t">
        <div className="mx-auto flex max-w-md items-center justify-between px-4 py-3 transition-colors duration-300" style={{ color: dark ? '#fff' : '#123B67' }}>
          <span className="flex items-center gap-1.5 text-lg font-bold tracking-tight"><ShieldCheck size={22} className={dark ? 'text-white' : 'text-action'} />{t('brand')}</span>
          <LanguagePill dark={dark} />
        </div>
      </header>
      <main className="mx-auto max-w-md pb-nav">{children}</main>
    </motion.div>
  )
}

function Home({ user, needAuth, go, onFiled }: { user: User | null; needAuth: () => void; go: (t: Tab) => void; onFiled: () => void }) {
  const { t } = useTranslation()
  const { scrollY } = useScroll()
  const o = useTransform(scrollY, [0, 240], [1, 0]), y = useTransform(scrollY, [0, 240], [0, -36])
  const goSubmit = () => document.getElementById('submit')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  return (
    <>
      <motion.section style={{ opacity: o, y }} className="relative flex min-h-[78svh] flex-col justify-center overflow-hidden px-5 pb-16 text-white">
        <svg aria-hidden viewBox="0 0 200 120" className="pointer-events-none absolute -right-10 bottom-8 w-72 opacity-[.07]" fill="none" stroke="#fff" strokeWidth="2">
          <path d="M10 110h180M30 110V60M60 110V60M90 110V60M110 110V60M140 110V60M170 110V60M20 60h160M100 15l80 45H20z" /></svg>
        <motion.h1 initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: .1, duration: .5 }} className="text-[34px] font-bold leading-tight">{t('h1')}</motion.h1>
        <motion.p initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: .22, duration: .5 }} className="mt-3 max-w-sm text-base text-white/80">{t('p')}</motion.p>
        <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: .34, duration: .5 }} className="mt-7 flex flex-col gap-3">
          <button onClick={goSubmit} className="rounded-2xl bg-action py-4 text-base font-semibold text-white shadow-lg shadow-black/20 transition active:scale-[.98]">{t('register')}</button>
          <button onClick={() => (user ? go('mine') : needAuth())} className="rounded-2xl border border-white/30 py-3.5 text-base font-medium text-white transition active:scale-[.98]">{t('track')}</button>
        </motion.div>
      </motion.section>
      <div className="-mt-6 rounded-t-3xl bg-[#F6FAFC] px-4 pb-4 pt-6">
        <Reveal><SubmitForm user={user} needAuth={needAuth} onFiled={onFiled} /></Reveal>
      </div>
    </>
  )
}

function Mine({ user, items, reload }: { user: User; items: Item[] | null; reload: () => void }) {
  const { t, i18n } = useTranslation(); const loc = LOCALE[i18n.language]
  const [sel, setSel] = useState<string | null>(null)
  const [d, setD] = useState<{ grievance: Item & { assigned_to?: string }; status_history: Hist[] } | null>(null)
  const [msg, setMsg] = useState('')
  const load = useCallback((ref: string) => api(`/grievances/${encodeURIComponent(ref)}`).then(setD).catch(() => setMsg(t('err'))), [t])
  useEffect(() => { if (sel) { setD(null); setMsg(''); load(sel) } }, [sel, load])
  async function act(path: string, json?: unknown, ok?: string) {
    try { await api(path, { method: 'POST', json }); setMsg(ok || ''); load(sel!); reload() } catch { setMsg(t('err')) }
  }
  if (sel) return (
    <div className="px-4 pt-2">
      <button onClick={() => { setSel(null); reload() }} className="mb-3 flex items-center gap-1 text-sm font-medium text-trust"><ChevronLeft size={18} />{t('nav_mine')}</button>
      <div className="rounded-3xl bg-white p-4 shadow-[0_8px_24px_-12px_rgba(18,59,103,.18)]">
        <div className="flex items-center justify-between gap-2">
          <div className="font-mono text-sm font-semibold">{sel}</div>
          {typeof window !== 'undefined' && 'speechSynthesis' in window && d && (
            <button type="button" onClick={() => {
              const u = new SpeechSynthesisUtterance(`${sel}. Status ${d.grievance.status}. ${d.grievance.raw_text}`)
              u.lang = loc
              window.speechSynthesis.cancel(); window.speechSynthesis.speak(u)
            }} className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-2.5 py-1 text-xs font-medium text-trust">
              <Volume2 size={14} /> Listen
            </button>
          )}
        </div>
        <p className="mt-2 text-[11px] uppercase tracking-wide text-slate-500">{t('original')}</p>
        <p className="mb-4 whitespace-pre-wrap text-[15px]">{d?.grievance.raw_text ?? ''}</p>
        {d && <>
          <Timeline status={d.grievance.status} history={d.status_history} />
          {d.grievance.due_date && <p className="mt-4 text-xs text-slate-500">{t('due')}: {fmt(d.grievance.due_date, loc)}</p>}
          {d.grievance.status === 'RESOLVED' && (
            <div className="mt-4 rounded-2xl bg-mint p-3 text-sm"><p className="font-medium">{t('resolved_q')}</p>
              <div className="mt-2 flex gap-2">
                <button onClick={() => act(`/grievances/${sel}/confirm-resolution`, undefined, t('thanks'))} className="flex-1 rounded-xl bg-action py-2.5 font-semibold text-white">{t('yes_resolved')}</button>
                <button onClick={() => { const r = prompt(t('resolved_q')); if (r && r.trim().length > 2) act(`/grievances/${sel}/dispute`, { dispute_reason: r.trim() }, t('reopened')) }} className="flex-1 rounded-xl border border-trust/30 py-2.5 font-medium">{t('reopen')}</button></div></div>)}
        </>}
        {msg && <p role="status" className="mt-3 text-sm text-trust">{msg}</p>}
      </div>
    </div>
  )
  return (
    <div className="px-4 pt-2">
      <h1 className="mb-3 text-xl font-bold">{t('nav_mine')}</h1>
      {items === null ? <p className="text-slate-500">{t('wait')}</p> : items.length === 0 ? <p className="rounded-2xl bg-ice p-4 text-sm text-slate-600">{t('empty')}</p> :
        <ul className="space-y-3">{items.map((g, i) => (
          <motion.li key={g.reference_no} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 8) * .05 }}>
            <button onClick={() => setSel(g.reference_no)} className="w-full rounded-2xl bg-white p-4 text-left shadow-[0_1px_2px_rgba(18,59,103,.06),0_8px_24px_-14px_rgba(18,59,103,.2)] transition active:scale-[.99]">
              <div className="flex items-center justify-between gap-2"><span className="font-mono text-xs font-semibold">{g.reference_no}</span>
                <span className="rounded-full bg-mint px-2.5 py-0.5 text-[11px] font-semibold text-action">{t(`s${stageOf(g.status)}`)}</span></div>
              <p className="mt-1.5 line-clamp-2 text-[15px]">{g.raw_text}</p>
              <p className="mt-1 text-xs text-slate-500">{g.locality}, {g.taluka} · {fmt(g.created_at, loc)}</p></button>
          </motion.li>))}</ul>}
    </div>
  )
}

type PublicStats = { live_total: number; live_resolved: number; historical_total: number; overall_resolution_rate_pct: number; top_departments: { department_id: string; department_name: string; live_cases: number }[] }
function Updates({ items }: { items: Item[] | null }) {
  const { t, i18n } = useTranslation(); const n = new Intl.NumberFormat(LOCALE[i18n.language])
  const [pub, setPub] = useState<PublicStats | null>(null)
  useEffect(() => { api<PublicStats>('/public/stats').then(setPub).catch(() => {}) }, [])
  const all = items || [], fin = all.filter(g => ['RESOLVED', 'CITIZEN_SATISFIED'].includes(g.status)).length
  const tile = (l: string, v: number, c: string) => <div className="rounded-2xl bg-white p-4 text-center shadow-sm"><div className="text-3xl font-bold" style={{ color: c }}>{n.format(v)}</div><div className="mt-1 text-xs text-slate-500">{l}</div></div>
  return <div className="space-y-4 px-4 pt-2">
    <div><h1 className="text-xl font-bold">{t('nav_updates')}</h1><p className="mb-3 text-sm text-slate-500">{t('updates_note')}</p>
      <Reveal className="grid grid-cols-3 gap-3">{tile(t('total'), all.length, '#123B67')}{tile(t('inprog'), all.length - fin, '#B45309')}{tile(t('done'), fin, '#15966A')}</Reveal>
    </div>
    {pub && (
      <div className="rounded-3xl bg-white p-4 shadow-sm">
        <h2 className="text-sm font-bold text-trust">Nanded District Transparency</h2>
        <p className="mt-0.5 text-xs text-slate-500">Public aggregate performance (zero PII)</p>
        <div className="mt-3 grid grid-cols-3 gap-2 text-center">
          <div className="rounded-2xl bg-ice p-2.5"><div className="text-lg font-bold text-action">{pub.overall_resolution_rate_pct}%</div><div className="text-[11px] text-slate-500">Resolution Rate</div></div>
          <div className="rounded-2xl bg-ice p-2.5"><div className="text-lg font-bold text-trust">{n.format(pub.live_resolved)}</div><div className="text-[11px] text-slate-500">Live Resolved</div></div>
          <div className="rounded-2xl bg-ice p-2.5"><div className="text-lg font-bold text-trust">{n.format(pub.historical_total)}</div><div className="text-[11px] text-slate-500">Past Cases</div></div>
        </div>
      </div>
    )}
  </div>
}

function Profile({ user, logout }: { user: User | null; logout: () => void }) {
  const { t } = useTranslation()
  return <div className="px-4 pt-2"><h1 className="mb-3 text-xl font-bold">{t('nav_profile')}</h1>
    {user && <div className="space-y-3 rounded-3xl bg-white p-4 shadow-sm">
      <div><div className="text-lg font-semibold">{user.full_name || user.username}</div><div className="text-sm text-slate-500">@{user.username}</div></div>
      {user.role !== 'CITIZEN' && <a href="/staff" className="flex items-center gap-2 rounded-xl bg-ice p-3 text-sm font-medium"><ExternalLink size={16} />{t('open_staff')}</a>}
      <button onClick={logout} className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 py-3 font-medium"><LogOut size={18} />{t('logout')}</button></div>}</div>
}

export default function App() {
  const [tab, setTab] = useState<Tab>('home'), [user, setUser] = useState<User | null>(null)
  const [auth, setAuth] = useState(false), [items, setItems] = useState<Item[] | null>(null)
  const reload = useCallback(() => api<{ items: Item[] }>('/my/grievances?limit=100').then(r => setItems(r.items)).catch(() => setItems([])), [])
  useEffect(() => { if (tok.get()) api<User>('/auth/me').then(setUser).catch(() => tok.clear()) }, [])
  useEffect(() => { if (user?.role === 'CITIZEN') reload(); else setItems(null) }, [user, reload])
  useEffect(() => { window.scrollTo(0, 0) }, [tab])
  const onAuth = (u: User) => { setAuth(false); if (u.role !== 'CITIZEN') { window.location.href = '/staff'; return } setUser(u) }
  const logout = () => { tok.clear(); setUser(null); setItems(null); setTab('home') }
  const change = (t: Tab) => { if (!user && (t === 'mine' || t === 'updates')) { setAuth(true); return } setTab(t) }
  const cit = user?.role === 'CITIZEN' ? user : null
  return (
    <MotionConfig reducedMotion="user">
      <Frame key={tab === 'home' ? 'h' : 'o'} home={tab === 'home'}>
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={tab} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: .2 }}>
            {tab === 'home' && <Home user={cit} needAuth={() => setAuth(true)} go={change} onFiled={reload} />}
            {tab === 'mine' && cit && <Mine user={cit} items={items} reload={reload} />}
            {tab === 'updates' && <Updates items={items} />}
            {tab === 'profile' && (user ? <Profile user={user} logout={logout} /> : <div className="px-4 pt-6"><button onClick={() => setAuth(true)} className="w-full rounded-xl bg-action py-3.5 font-semibold text-white">Login / Sign up</button></div>)}
          </motion.div>
        </AnimatePresence>
      </Frame>
      <BottomNav tab={tab} onChange={change} />
      <AnimatePresence>{auth && <AuthSheet onDone={onAuth} onClose={() => setAuth(false)} />}</AnimatePresence>
    </MotionConfig>
  )
}
