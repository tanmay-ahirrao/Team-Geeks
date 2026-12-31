import { useState } from 'react'
import { motion } from 'framer-motion'
import { X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { api, tok, type User } from '../api'
export default function AuthSheet({ onDone, onClose }: { onDone: (u: User) => void; onClose: () => void }) {
  const { t } = useTranslation()
  const [reg, setReg] = useState(false), [u, setU] = useState(''), [p, setP] = useState(''), [n, setN] = useState('')
  const [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  async function go() {
    setBusy(true); setErr('')
    try {
      const r = await api<{ access_token: string; user: User }>(reg ? '/auth/register' : '/auth/login', { method: 'POST', json: { username: u.trim(), password: p, ...(reg ? { full_name: n.trim() } : { portal: 'citizen' }) } })
      tok.set(r.access_token); onDone(r.user)
    } catch (e) { setErr((e as Error).message === '429' ? t('wait') : (e as Error).message) } finally { setBusy(false) }
  }
  const inp = 'w-full rounded-xl border border-slate-300 bg-white px-3.5 py-3 text-base text-trust placeholder:text-slate-400'
  return (
    <div className="fixed inset-0 z-50 flex items-end bg-trust/50" onClick={onClose}>
      <motion.div role="dialog" aria-modal initial={{ y: '100%' }} animate={{ y: 0 }} transition={{ type: 'spring', damping: 32, stiffness: 320 }}
        onClick={e => e.stopPropagation()} className="mx-auto w-full max-w-md rounded-t-3xl bg-white p-5 safe-b">
        <div className="mb-3 flex items-center justify-between"><h2 className="text-lg font-semibold">{reg ? t('signup') : t('login')}</h2>
          <button aria-label="Close" onClick={onClose} className="rounded-full p-2 text-slate-500"><X size={20} /></button></div>
        <p className="mb-3 text-sm text-slate-600">{t('login_need')}</p>
        <div className="space-y-2.5">
          {reg && <input className={inp} placeholder={t('fullname')} value={n} onChange={e => setN(e.target.value)} autoComplete="name" />}
          <input className={inp} placeholder={t('username')} value={u} onChange={e => setU(e.target.value)} autoComplete="username" autoCapitalize="none" />
          <input className={inp} type="password" placeholder={t('password')} value={p} onChange={e => setP(e.target.value)} autoComplete={reg ? 'new-password' : 'current-password'} onKeyDown={e => e.key === 'Enter' && go()} />
        </div>
        {err && <p role="alert" className="mt-2 text-sm text-red-600">{err}</p>}
        <button disabled={busy || !u || !p} onClick={go} className="mt-4 w-full rounded-xl bg-action py-3.5 font-semibold text-white transition active:scale-[.98] disabled:opacity-50">{reg ? t('signup') : t('login')}</button>
        <button onClick={() => { setReg(!reg); setErr('') }} className="mt-3 w-full text-sm font-medium text-trust underline-offset-2 hover:underline">{reg ? t('login') : t('signup')}</button>
      </motion.div>
    </div>
  )
}
