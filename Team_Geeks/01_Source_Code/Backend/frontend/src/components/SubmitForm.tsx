import { useState, useRef } from 'react'
import { motion } from 'framer-motion'
import { Send, CheckCircle2, ShieldCheck, Mic, Camera, MessageSquare, FileText, Volume2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { api, tok, type User } from '../api'

const LEVEL_NAMES: Record<string, string> = { L1: 'Minimal', L2: 'Low', L3: 'Moderate', L4: 'High', L5: 'Severe', L6: 'Emergency' }
const levelName = (l?: string) => (l && LEVEL_NAMES[l] ? `${l} ${LEVEL_NAMES[l]}` : l || '-')

type Draft = { description: string; category_name?: string; category_id?: string; category_confidence?: number; locality?: string; taluka?: string; urgency?: string; is_ready_for_confirmation?: boolean }
type SubmitResult = {
  ref: string
  token?: string
  priority?: string
  escalated?: boolean
  sensitive: boolean
  photo?: { ok: boolean; phash?: string | null; reasons?: string[] }
  duplicate?: { incident_id: number; report_count?: number; note?: string }
  recurrence?: { verified: boolean; matching_past_count: number; note: string }
}

const TALUKAS = [
  'Nanded', 'Ardhapur', 'Mudkhed', 'Bhokar', 'Biloli', 'Degloor', 'Kandhar',
  'Loha', 'Naigaon', 'Hadgaon', 'Kinwat', 'Mahur', 'Dharmabad', 'Umri', 'Himayatnagar', 'Mukhed'
]

export default function SubmitForm({ user, needAuth, onFiled }: { user: User | null; needAuth: () => void; onFiled: () => void }) {
  const { t } = useTranslation()
  const [mode, setMode] = useState<'form' | 'chat'>('form')

  // Quick Form state
  const [desc, setDesc] = useState('')
  const [taluka, setTaluka] = useState('Nanded')
  const [locality, setLocality] = useState('')
  const [pincode, setPincode] = useState('')
  const [extra, setExtra] = useState('')
  const [isRecurring, setIsRecurring] = useState(false)
  const [photoFile, setPhotoFile] = useState<File | null>(null)
  const photoRef = useRef<HTMLInputElement>(null)

  // Chat / Voice state
  const [text, setText] = useState(''), [hist, setHist] = useState<{ role: string; content: string }[]>([])
  const [reply, setReply] = useState(''), [draft, setDraft] = useState<Draft | null>(null)
  const [aiMode, setAiMode] = useState<'live' | 'fallback' | null>(null)
  const [transcriptBox, setTranscriptBox] = useState<{ text: string; lang: string } | null>(null)
  const voiceRef = useRef<HTMLInputElement>(null)

  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [done, setDone] = useState<SubmitResult | null>(null)
  const fail = (e: Error) => setErr(e.message === '429' ? t('wait') : e.message || t('err'))

  async function submitForm() {
    if (!desc.trim()) return
    if (!user) return needAuth()
    setBusy(true); setErr(''); setDone(null)
    try {
      const fd = new FormData()
      fd.append('description', desc.trim())
      fd.append('taluka', taluka)
      fd.append('locality', locality.trim() || 'General Area')
      if (pincode.trim()) fd.append('pincode', pincode.trim())
      if (extra.trim()) fd.append('additional_info', extra.trim())
      if (isRecurring) fd.append('is_recurring', 'true')
      if (photoFile) fd.append('photo', photoFile)
      const r = await fetch('/api/grievances/submit', {
        method: 'POST',
        headers: tok.get() ? { Authorization: 'Bearer ' + tok.get() } : {},
        body: fd,
      })
      const d = await r.json()
      if (!r.ok) throw new Error(typeof d?.detail === 'string' ? d.detail : t('err'))
      setDone({
        ref: d.reference_no,
        token: d.incident_token,
        priority: d.priority,
        escalated: d.urgency_escalated,
        sensitive: d.decision?.verdict === 'SENSITIVE_HOLD',
        photo: d.photo_analysis,
        duplicate: d.duplicate_grouping,
        recurrence: d.recurrence_evaluation,
      })
      setDesc(''); setLocality(''); setPincode(''); setExtra(''); setIsRecurring(false); setPhotoFile(null)
      onFiled()
    } catch (e) { fail(e as Error) } finally { setBusy(false) }
  }

  async function sendMessage(m: string) {
    if (!m.trim()) return
    if (!user) return needAuth()
    setBusy(true); setErr(''); setDone(null)
    try {
      const d = await api('/intake/chat', { method: 'POST', json: { conversation_history: hist, message: m.trim() } })
      setHist([...hist, { role: 'user', content: m.trim() }, { role: 'assistant', content: d.assistant_reply }])
      setReply(d.assistant_reply); setText(''); setTranscriptBox(null)
      if (d.ai_mode) setAiMode(d.ai_mode)
      setDraft(d.draft?.is_ready_for_confirmation ? d.draft : null)
    } catch (e) { fail(e as Error) } finally { setBusy(false) }
  }

  async function handleVoiceUpload(file: File) {
    if (!user) return needAuth()
    setBusy(true); setErr(''); setDone(null)
    try {
      const fd = new FormData()
      fd.append('file', file)
      fd.append('conversation_history', JSON.stringify(hist))
      const r = await fetch('/api/intake/voice', {
        method: 'POST',
        headers: tok.get() ? { Authorization: 'Bearer ' + tok.get() } : {},
        body: fd,
      })
      const d = await r.json()
      if (!r.ok) throw new Error(typeof d?.detail === 'string' ? d.detail : t('err'))
      if (d.ai_mode) setAiMode(d.ai_mode)
      if (d.transcription?.needs_confirmation) {
        setTranscriptBox({ text: d.transcription.transcript || '', lang: d.transcription.detected_language || 'Unknown' })
      }
    } catch (e) { fail(e as Error) } finally { setBusy(false) }
  }

  async function confirmDraft() {
    if (!draft || busy) return
    setBusy(true); setErr('')
    try {
      const d = await api('/intake/confirm', { method: 'POST', json: { draft } })
      setDone({
        ref: d.reference_no,
        token: d.incident_token,
        sensitive: d.decision?.verdict === 'SENSITIVE_HOLD',
        duplicate: d.duplicate_grouping,
      })
      setDraft(null); setHist([]); setReply(''); onFiled()
    } catch (e) { fail(e as Error) } finally { setBusy(false) }
  }

  return (
    <section id="submit" aria-labelledby="sub-h" className="rounded-3xl bg-white p-4 shadow-[0_1px_2px_rgba(18,59,103,.06),0_8px_24px_-12px_rgba(18,59,103,.18)]">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="inline-flex rounded-xl bg-ice p-1 text-xs font-semibold">
          <button type="button" onClick={() => setMode('form')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${mode === 'form' ? 'bg-white text-trust shadow-sm' : 'text-slate-500'}`}>
            <FileText size={14} /> Quick Form
          </button>
          <button type="button" onClick={() => setMode('chat')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${mode === 'chat' ? 'bg-white text-trust shadow-sm' : 'text-slate-500'}`}>
            <MessageSquare size={14} /> AI Chat / Voice
          </button>
        </div>
        {aiMode && mode === 'chat' && (
          <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${aiMode === 'live' ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}`}>
            {aiMode === 'live' ? 'Live AI' : 'Offline Fallback AI'}
          </span>
        )}
      </div>

      {mode === 'form' ? (
        <div className="space-y-3">
          <div>
            <label id="sub-h" htmlFor="q-desc" className="mb-1.5 block text-[15px] font-semibold">{t('describe')}</label>
            <textarea id="q-desc" rows={3} maxLength={3000} value={desc} onChange={e => setDesc(e.target.value)} placeholder={t('ph')}
              className="w-full resize-none rounded-2xl border border-slate-200 bg-ice/50 p-3 text-base text-trust placeholder:text-slate-400" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label htmlFor="q-tal" className="mb-1 block text-xs font-medium text-slate-600">Taluka</label>
              <select id="q-tal" value={taluka} onChange={e => setTaluka(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-ice/50 px-3 py-2 text-sm text-trust">
                {TALUKAS.map(tl => <option key={tl} value={tl}>{tl}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="q-pin" className="mb-1 block text-xs font-medium text-slate-600">Pincode (optional)</label>
              <input id="q-pin" type="text" maxLength={6} value={pincode} onChange={e => setPincode(e.target.value)} placeholder="431601"
                className="w-full rounded-xl border border-slate-200 bg-ice/50 px-3 py-2 text-sm text-trust placeholder:text-slate-400" />
            </div>
          </div>
          <div>
            <label htmlFor="q-loc" className="mb-1 block text-xs font-medium text-slate-600">Address / Locality / Landmark</label>
            <input id="q-loc" type="text" maxLength={150} value={locality} onChange={e => setLocality(e.target.value)} placeholder="e.g. Vazirabad Bus Stand"
              className="w-full rounded-xl border border-slate-200 bg-ice/50 px-3 py-2 text-sm text-trust placeholder:text-slate-400" />
          </div>
          <div className="flex items-center gap-2">
            <input ref={photoRef} type="file" accept="image/*" className="hidden" onChange={e => setPhotoFile(e.target.files?.[0] || null)} />
            <button type="button" onClick={() => photoRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium text-trust hover:bg-slate-50">
              <Camera size={14} /> {photoFile ? photoFile.name : 'Attach Photo (optional)'}
            </button>
            <input type="text" maxLength={300} value={extra} onChange={e => setExtra(e.target.value)} placeholder="Extra info (optional)"
              className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-ice/50 px-3 py-2 text-xs text-trust placeholder:text-slate-400" />
          </div>
          <label className="flex cursor-pointer items-center justify-between rounded-xl border border-slate-200 bg-ice/40 px-3 py-2 text-xs text-trust">
            <span>Is this problem rising continuously / repeatedly?</span>
            <input type="checkbox" checked={isRecurring} onChange={e => setIsRecurring(e.target.checked)} className="h-4 w-4 accent-action" />
          </label>
          <button disabled={busy || !desc.trim()} onClick={submitForm}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-trust py-3.5 font-semibold text-white transition active:scale-[.98] disabled:opacity-50">
            <Send size={18} />{busy ? t('wait') : 'Submit Complaint & Generate Token'}
          </button>
        </div>
      ) : (
        <div>
          <label id="sub-h" htmlFor="desc" className="mb-1.5 block text-[15px] font-semibold">{t('describe')}</label>
          <textarea id="desc" rows={4} maxLength={2000} value={text} onChange={e => setText(e.target.value)} placeholder={t('ph')}
            className="w-full resize-none rounded-2xl border border-slate-200 bg-ice/50 p-3.5 text-base text-trust placeholder:text-slate-400" />
          <div className="mt-1.5 flex items-center justify-between gap-2">
            <p className="text-xs text-slate-500">{t('how')}</p>
            <input ref={voiceRef} type="file" accept="audio/*" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f) handleVoiceUpload(f); e.target.value = '' }} />
            <button type="button" disabled={busy} onClick={() => voiceRef.current?.click()}
              className="inline-flex shrink-0 items-center gap-1 rounded-xl border border-slate-200 px-2.5 py-1 text-xs font-medium text-trust hover:bg-slate-50 disabled:opacity-50">
              <Mic size={14} /> Voice
            </button>
          </div>
          {transcriptBox && (
            <div className="mt-3 rounded-2xl border border-amber-200 bg-amber-50/70 p-3 text-sm">
              <p className="mb-1.5 font-semibold text-trust">Is this what you said? ({transcriptBox.lang})</p>
              <textarea rows={2} value={transcriptBox.text} onChange={e => setTranscriptBox({ ...transcriptBox, text: e.target.value })}
                className="w-full rounded-xl border border-amber-200 bg-white p-2 text-sm text-trust" />
              <div className="mt-2 flex gap-2">
                <button type="button" disabled={busy || !transcriptBox.text.trim()} onClick={() => sendMessage(transcriptBox.text)}
                  className="rounded-xl bg-action px-3 py-1.5 text-xs font-semibold text-white">Confirm Transcript</button>
                <button type="button" onClick={() => setTranscriptBox(null)}
                  className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600">Cancel</button>
              </div>
            </div>
          )}
          {reply && (
            <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="mt-3 rounded-2xl bg-mint p-3 text-sm">
              <p className="whitespace-pre-wrap">{reply}</p>
              {typeof window !== 'undefined' && 'speechSynthesis' in window && (
                <button type="button" onClick={() => {
                  const u = new SpeechSynthesisUtterance(reply)
                  u.lang = /[\u0900-\u097F]/.test(reply) ? 'mr-IN' : 'en-IN'
                  window.speechSynthesis.cancel(); window.speechSynthesis.speak(u)
                }} className="mt-2 inline-flex items-center gap-1 rounded-lg bg-white px-2 py-1 text-[11px] font-medium text-trust">
                  <Volume2 size={12} /> Listen
                </button>
              )}
            </motion.div>
          )}
          {draft && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mt-3 rounded-2xl border border-action/30 p-3.5 text-sm">
              <h3 className="mb-2 font-semibold text-action">{t('confirm_title')}</h3>
              <dl className="space-y-1"><div><dt className="inline text-slate-500">{t('issue')}: </dt><dd className="inline">{draft.description}</dd></div>
                <div><dt className="inline text-slate-500">{t('where')}: </dt><dd className="inline">{[draft.locality, draft.taluka].filter(Boolean).join(', ')}</dd></div>
                <div><dt className="inline text-slate-500">{t('urgency')}: </dt><dd className="inline">{levelName(draft.urgency)}</dd></div></dl>
              <button disabled={busy} onClick={confirmDraft} className="mt-3 w-full rounded-xl bg-action py-3 font-semibold text-white transition active:scale-[.98] disabled:opacity-60">{t('confirm')}</button>
            </motion.div>)}
          <button disabled={busy || !text.trim()} onClick={() => sendMessage(text)} className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl bg-trust py-3.5 font-semibold text-white transition active:scale-[.98] disabled:opacity-50">
            <Send size={18} />{busy ? t('wait') : t('send')}</button>
        </div>
      )}

      {done && (
        <motion.div initial={{ opacity: 0, scale: .97 }} animate={{ opacity: 1, scale: 1 }} className="mt-3 rounded-2xl bg-mint p-3.5 text-sm space-y-1">
          <div className="flex items-center gap-2 font-semibold text-action"><CheckCircle2 size={18} />{t('registered')}</div>
          <p>{t('refno')}: <code className="rounded bg-white px-1.5 py-0.5 font-mono">{done.ref}</code></p>
          {done.token && <p>Department Token: <code className="rounded bg-white px-1.5 py-0.5 font-mono text-xs">{done.token}</code></p>}
          {done.priority && <p>Priority: <strong className={done.escalated ? 'text-amber-700' : ''}>{levelName(done.priority)}{done.escalated ? ' (Escalated)' : ''}</strong></p>}
          {done.duplicate && <p className="text-xs text-trust">A similar report was found. An officer will check before any reports are linked.</p>}
          {done.recurrence && <p className={`text-xs ${done.recurrence.verified ? 'font-medium text-amber-800' : 'text-slate-600'}`}>{done.recurrence.note}</p>}
          {done.photo && !done.photo.ok && done.photo.reasons?.length ? <p className="text-xs text-amber-700">Photo note: {done.photo.reasons.join(' ')}</p> : null}
          {done.sensitive && <p className="mt-1 flex gap-1.5 text-trust"><ShieldCheck size={16} className="mt-0.5 shrink-0" />{t('sensitive')}</p>}
        </motion.div>)}
      {err && <p role="alert" className="mt-2 text-sm text-red-600">{err}</p>}
    </section>
  )
}
