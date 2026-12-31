import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Check } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { fmt } from '../api'
import { LOCALE } from '../i18n'
export type Hist = { to_status: string; timestamp: string; actor?: string; note?: string | null }
// backend status -> index of current stage (0..5)
export const stageOf = (s: string) => ({ RECEIVED: 0, TRIAGED: 1, SENSITIVE_HOLD: 1, ESCALATED: 2, IN_PROGRESS: 3, DISPUTED_REOPENED: 3, RESOLVED: 5, CITIZEN_SATISFIED: 5 } as Record<string, number>)[s] ?? 0
const STAGE_STATUSES: string[][] = [['RECEIVED'], ['TRIAGED', 'SENSITIVE_HOLD'], ['ESCALATED'], ['IN_PROGRESS', 'DISPUTED_REOPENED'], [], ['RESOLVED']]
export default function Timeline({ status, history }: { status: string; history: Hist[] }) {
  const { t, i18n } = useTranslation()
  const cur = stageOf(status), finished = status === 'RESOLVED' || status === 'CITIZEN_SATISFIED'
  const [open, setOpen] = useState<number | null>(null)
  return (
    <ol className="relative">
      {[0, 1, 2, 3, 4, 5].map(i => {
        const done = i < cur || (finished && i === 5), now = i === cur && !finished
        const ts = history.find(h => STAGE_STATUSES[i].includes(h.to_status))?.timestamp
        const show = open === i || now
        return (
          <motion.li key={i} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.07, duration: 0.35 }} className="relative flex gap-3 pb-6 last:pb-0">
            {i < 5 && <motion.span aria-hidden className="absolute left-[13px] top-7 -bottom-0 w-[2px] origin-top" style={{ background: i < cur ? '#15966A' : '#E2E8F0' }}
              initial={{ scaleY: 0 }} animate={{ scaleY: 1 }} transition={{ delay: i * 0.07 + 0.15, duration: 0.3 }} />}
            <span className="relative z-10 mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2"
              style={{ background: done ? '#15966A' : '#fff', borderColor: done || now ? '#15966A' : '#CBD5E1' }}>
              {done ? <Check size={14} className="text-white" strokeWidth={3} /> : now ? <span className="relative flex h-3 w-3"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-action opacity-60 motion-reduce:animate-none" /><span className="relative h-3 w-3 rounded-full bg-action" /></span> : null}
            </span>
            <button onClick={() => setOpen(open === i ? null : i)} aria-expanded={show} className="min-w-0 flex-1 text-left">
              <div className="flex items-baseline justify-between gap-2">
                <span className={`text-[15px] ${now ? 'font-semibold text-trust' : done ? 'font-medium text-trust' : 'text-slate-400'}`}>{t(`s${i}`)}</span>
                {ts && <span className="shrink-0 text-[11px] text-slate-500">{fmt(ts, LOCALE[i18n.language])}</span>}
              </div>
              <AnimatePresence initial={false}>{show && <motion.p key="d" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden pt-1 text-sm text-slate-600">{t(`d${i}`)}</motion.p>}</AnimatePresence>
            </button>
          </motion.li>
        )
      })}
      {history.some(h => h.actor === 'Autonomous Agent' && h.note) && (
        <li className="mt-4 rounded-2xl bg-slate-50 p-3 text-xs text-slate-600">
          <p className="mb-1.5 font-semibold text-trust">Autonomous Follow-ups</p>
          <ul className="space-y-1">
            {history.filter(h => h.actor === 'Autonomous Agent' && h.note).map((h, idx) => (
              <li key={idx} className="flex justify-between gap-2">
                <span>{h.note}</span>
                <span className="shrink-0 text-[11px] text-slate-400">{fmt(h.timestamp, LOCALE[i18n.language])}</span>
              </li>
            ))}
          </ul>
        </li>
      )}
    </ol>
  )
}
