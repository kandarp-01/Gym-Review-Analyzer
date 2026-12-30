import { useEffect, useRef, useState } from 'react'
import { ArrowUp, Bot, ChevronDown, MessageSquareText, Minus, Star, Trash2, UserRound, X } from 'lucide-react'
import { api } from '../services/api.js'

const newSession = () => globalThis.crypto?.randomUUID?.() ?? `chat-${Date.now()}-${Math.random().toString(16).slice(2)}`
const errorMessage = 'Could not get an answer. Check that analysis is available and Ollama is running, then retry.'

function ReviewEvidence({ review }) {
  const [expanded, setExpanded] = useState(false)
  const text = review.review_text ?? ''
  return <article className="mt-2 rounded-lg border border-line bg-surface p-2.5 text-left">
    <button type="button" aria-expanded={expanded} onClick={() => setExpanded((value) => !value)} className="w-full text-left">
      <span className="flex items-center justify-between gap-2"><span className="truncate text-[10px] font-semibold text-ink">{review.dimension ?? 'Review evidence'}</span><span className="flex items-center gap-1 text-[10px] text-muted">{review.rating != null && <><Star size={11} className="fill-current text-warn" />{review.rating}</>}<ChevronDown size={13} /></span></span>
      <span className="mt-1 block text-[11px] leading-4 text-body">{text.length > 180 ? `${text.slice(0, 180)}…` : text}</span>
      <span className="mt-1 block text-[9px] text-muted">{review.review_date || 'Date unavailable'}{review.sentiment ? ` · ${review.sentiment}` : ''}</span>
    </button>
    {expanded && <div className="mt-2 border-t border-line pt-2"><p className="whitespace-pre-wrap break-words text-[11px] leading-5 text-body">{text}</p>
      {review.review_link && /^https?:\/\//i.test(review.review_link) && <a href={review.review_link} target="_blank" rel="noreferrer" className="mt-2 inline-block text-[10px] font-semibold text-brand underline">Open original review</a>}
      <button type="button" onClick={() => { window.location.hash = `/reviews?review_id=${encodeURIComponent(review.review_id)}` }} className="mt-2 block text-[10px] font-semibold text-brand underline">Open in review explorer</button>
    </div>}
  </article>
}

function AssistantMessage({ message }) {
  const source = message.source_type === 'MIXED' ? 'Analysis + reviews' : message.source_type === 'ORIGINAL_REVIEWS' ? 'Original reviews' : message.source_type === 'EXISTING_ANALYSIS' ? 'Existing analysis' : ''
  return <div className="max-w-[90%] rounded-xl bg-subtle px-3 py-2.5 text-ink">
    <p className="whitespace-pre-wrap break-words text-[13px] leading-5">{message.content}</p>
    {source && <p className="mt-1.5 text-[9px] font-semibold uppercase tracking-wide text-muted">Source: {source}</p>}
    {message.reviews?.length > 0 && <div className="mt-2"><p className="text-[10px] font-semibold text-muted">Supporting reviews</p>{message.reviews.map((review) => <ReviewEvidence key={review.review_id} review={review} />)}</div>}
  </div>
}

export default function ChatWidget() {
  const [open, setOpen] = useState(false)
  const [minimized, setMinimized] = useState(false)
  const [sessionId, setSessionId] = useState(newSession)
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [suggestions, setSuggestions] = useState([])
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState(null)
  const endRef = useRef(null)
  const inFlight = useRef(false)

  useEffect(() => { endRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' }) }, [messages, busy, failure, open, minimized])
  useEffect(() => {
    if (!open || suggestions.length) return
    api.chatSuggestions().then((result) => setSuggestions(Array.isArray(result.suggestions) ? result.suggestions : [])).catch(() => setSuggestions([]))
  }, [open, suggestions.length])

  async function submit(value = draft, append = true) {
    const text = value.trim()
    if (!text || inFlight.current) return
    inFlight.current = true; setBusy(true); setFailure(null); setDraft('')
    if (append) setMessages((current) => [...current, { role: 'user', content: text }])
    try {
      const result = await api.sendChat({ session_id: sessionId, message: text })
      if (!result || typeof result.answer !== 'string' || !result.answer.trim()) throw new Error('The chat service returned an empty answer.')
      setMessages((current) => [...current, { role: 'assistant', content: result.answer, source_type: result.source_type, reviews: Array.isArray(result.supporting_reviews) ? result.supporting_reviews : [] }])
      if (result.session_id && result.session_id !== sessionId) setSessionId(result.session_id)
    } catch (error) {
      setFailure({ question: text, message: error.response?.data?.detail ?? error.message ?? errorMessage })
    } finally { inFlight.current = false; setBusy(false) }
  }

  async function clearConversation() {
    const oldSession = sessionId
    setMessages([]); setFailure(null); setSessionId(newSession())
    try { await api.clearChatSession(oldSession) } catch { /* local conversation is already cleared */ }
  }

  function onSubmit(event) { event.preventDefault(); submit() }
  function onKeyDown(event) { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); submit() } }

  return <div className="fixed inset-x-3 bottom-3 z-40 sm:inset-x-auto sm:bottom-6 sm:right-6 sm:w-[min(410px,calc(100vw-3rem))]">
    {!open ? <button type="button" aria-label="Ask Gym AI" onClick={() => { setOpen(true); setMinimized(false) }} className="ml-auto flex min-h-12 items-center gap-2 rounded-xl bg-brand px-4 text-sm font-semibold text-white shadow-lg hover:bg-brand-strong"><span className="grid size-7 place-items-center rounded-lg bg-white/15"><Bot size={17} /></span>Ask Gym AI</button> :
      <section aria-label="Gym Review Intelligence Assistant" className={`flex flex-col overflow-hidden rounded-xl border border-line bg-surface shadow-2xl ${minimized ? 'h-auto' : 'h-[min(600px,calc(100dvh-24px))] min-h-72'}`}>
        <header className="flex items-center gap-2.5 border-b border-line px-3.5 py-3"><span className="grid size-9 place-items-center rounded-[10px] bg-brand-soft text-brand"><Bot size={19} /></span><div className="min-w-0 flex-1"><h2 className="text-sm font-bold text-ink">Gym Review Assistant</h2><p className="text-[10px] text-muted">Grounded in the current analysis</p></div>
          {messages.length > 0 && <button type="button" aria-label="Clear conversation" onClick={clearConversation} disabled={busy} className="grid size-8 place-items-center rounded-md text-muted hover:bg-subtle disabled:opacity-40"><Trash2 size={15} /></button>}
          <button type="button" aria-label={minimized ? 'Restore chat' : 'Minimize chat'} onClick={() => setMinimized((value) => !value)} className="grid size-8 place-items-center rounded-md text-muted hover:bg-subtle">{minimized ? <ChevronDown size={16} /> : <Minus size={16} />}</button>
          <button type="button" aria-label="Close chat" onClick={() => setOpen(false)} className="grid size-8 place-items-center rounded-md text-muted hover:bg-subtle"><X size={16} /></button>
        </header>
        {!minimized && <><div className="flex-1 space-y-3 overflow-y-auto p-3.5" aria-live="polite">
          {messages.length === 0 && <div className="flex min-h-full flex-col justify-center"><div className="mb-4 text-center"><span className="mx-auto mb-2 grid size-10 place-items-center rounded-full bg-brand-soft text-brand"><MessageSquareText size={18} /></span><p className="text-[13px] font-semibold text-ink">Ask about the gym’s review analysis</p><p className="mt-1 text-xs leading-5 text-muted">Explore feedback, sentiment, ratings, and improvement areas.</p></div><div className="flex flex-col gap-2">{suggestions.map((item) => <button key={item} type="button" disabled={busy} onClick={() => submit(item)} className="rounded-lg border border-line px-3 py-2.5 text-left text-xs leading-5 text-body hover:border-brand/40 hover:bg-subtle disabled:opacity-50">{item}</button>)}</div></div>}
          {messages.map((message, index) => <div key={`${index}-${message.role}`} className={`flex items-end gap-2 ${message.role === 'user' ? 'justify-end' : ''}`}>{message.role === 'assistant' && <span className="grid size-6 shrink-0 place-items-center rounded-full bg-brand-soft text-brand"><Bot size={14} /></span>}{message.role === 'user' ? <p className="max-w-[86%] rounded-xl bg-brand px-3 py-2.5 text-[13px] leading-5 text-white">{message.content}</p> : <AssistantMessage message={message} />}{message.role === 'user' && <span className="grid size-6 shrink-0 place-items-center rounded-full bg-brand text-white"><UserRound size={13} /></span>}</div>)}
          {busy && <div role="status" className="flex items-center gap-2 pl-8 text-xs text-muted"><span className="size-2 animate-pulse rounded-full bg-brand" />Checking analysis and review evidence…</div>}
          {failure && <div role="alert" className="ml-8 rounded-lg border border-bad/20 bg-bad-soft px-3 py-2.5 text-xs leading-5 text-bad"><p>{failure.message || errorMessage}</p><button type="button" disabled={busy} onClick={() => submit(failure.question, false)} className="mt-1 font-semibold underline">Try again</button></div>}
          <div ref={endRef} />
        </div><form onSubmit={onSubmit} className="border-t border-line p-3"><div className="flex items-end gap-2"><textarea aria-label="Ask about gym reviews" rows={2} maxLength={2000} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={onKeyDown} placeholder="Ask about customer feedback…" className="min-h-10 min-w-0 flex-1 resize-none rounded-lg border border-line bg-page px-3 py-2 text-[13px] leading-5 text-ink outline-none placeholder:text-muted focus:border-brand" /><button type="submit" aria-label="Send question" disabled={busy || !draft.trim()} className="grid size-10 place-items-center rounded-lg bg-brand text-white hover:bg-brand-strong disabled:opacity-45"><ArrowUp size={18} /></button></div><p className="mt-1.5 text-[10px] text-muted">Enter to send · Shift+Enter for a new line</p></form></>}
      </section>}
  </div>
}
