import { motion } from 'framer-motion'
import { Home, ListChecks, BarChart3, User } from 'lucide-react'
import { useTranslation } from 'react-i18next'
export type Tab = 'home' | 'mine' | 'updates' | 'profile'
const T = [['home', Home, 'nav_home'], ['mine', ListChecks, 'nav_mine'], ['updates', BarChart3, 'nav_updates'], ['profile', User, 'nav_profile']] as const
export default function BottomNav({ tab, onChange }: { tab: Tab; onChange: (t: Tab) => void }) {
  const { t } = useTranslation()
  return (
    <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 safe-b backdrop-blur-sm">
      <ul className="mx-auto flex max-w-md">
        {T.map(([id, Icon, key]) => {
          const on = tab === id
          return (
            <li key={id} className="flex-1">
              <button onClick={() => onChange(id)} aria-current={on ? 'page' : undefined}
                className="relative flex w-full flex-col items-center gap-0.5 px-1 pb-2 pt-2.5 text-[11px] font-medium transition-colors"
                style={{ color: on ? '#15966A' : '#64748b' }}>
                {on && <motion.span layoutId="navbar" className="absolute inset-x-5 top-0 h-[3px] rounded-b-full bg-action" />}
                <Icon size={22} strokeWidth={on ? 2.4 : 1.8} />
                <span className="max-w-full truncate">{t(key)}</span>
              </button>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
