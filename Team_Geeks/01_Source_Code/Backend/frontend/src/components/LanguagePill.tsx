import { motion } from 'framer-motion'
import { useTranslation } from 'react-i18next'
const L: [string, string][] = [['mr', 'मराठी'], ['hi', 'हिन्दी'], ['en', 'English']]
export default function LanguagePill({ dark }: { dark: boolean }) {
  const { i18n } = useTranslation()
  return (
    <div role="radiogroup" aria-label="Language" className="relative flex rounded-full p-1 transition-colors duration-300"
      style={{ background: dark ? 'rgba(255,255,255,.14)' : '#EAF4F8' }}>
      {L.map(([code, label]) => {
        const on = i18n.language === code
        return (
          <button key={code} role="radio" aria-checked={on} onClick={() => i18n.changeLanguage(code)}
            className="relative isolate rounded-full px-3 py-1.5 text-[13px] font-medium transition-colors duration-300"
            style={{ color: on ? (dark ? '#123B67' : '#fff') : (dark ? '#fff' : '#123B67') }}>
            {on && <motion.span layoutId="langpill" className="absolute inset-0 -z-10 rounded-full"
              style={{ background: dark ? '#fff' : '#123B67' }} transition={{ type: 'spring', stiffness: 480, damping: 36 }} />}
            {label}
          </button>
        )
      })}
    </div>
  )
}
