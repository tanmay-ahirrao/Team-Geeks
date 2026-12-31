import { createRoot } from 'react-dom/client'
import './i18n'
import './index.css'
import App from './App'
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/static/app/sw.js').catch(() => {}))
}
createRoot(document.getElementById('root')!).render(<App />)
