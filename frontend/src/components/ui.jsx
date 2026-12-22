import { useEffect, useState } from 'react'
import { CircleHelp, Info, ShieldAlert } from 'lucide-react'
import { reviewsHref, sentimentOf } from '../utils/sentiment.js'

const CARD_TONES = {
  plain: 'border-line bg-surface',
  tinted: 'border-brand/20 bg-subtle',
  warm: 'border-warn/20 bg-warn-soft',
}

export function Card({ title, tone = 'plain', children }) {
  return (
    <section className={`min-w-0 rounded-[10px] border p-4 sm:p-5 ${CARD_TONES[tone]}`}>
      {title && <h2 className="mb-3.5 text-[15px] font-semibold tracking-tight">{title}</h2>}
      {children}
    </section>
  )
}

export function PageHeading({ eyebrow, title, description, action }) {
  return <div className="flex flex-wrap items-end justify-between gap-4">
    <div>
      {eyebrow && <p className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-[.11em] text-muted"><span aria-hidden="true" className="h-px w-4 bg-brand" />{eyebrow}</p>}
      <h1 className="mt-2 text-[27px] font-bold leading-tight tracking-[-.03em] sm:text-[34px]">{title}</h1>
      {description && <p className="mt-1.5 max-w-2xl text-sm leading-6 text-muted">{description}</p>}
    </div>
    {action}
  </div>
}

const NOTICE_TONES = {
  info: ['bg-info-soft text-info', Info],
  warn: ['bg-warn-soft text-warn', CircleHelp],
  error: ['bg-bad-soft text-bad', ShieldAlert],
}

export function Notice({ tone = 'warn', role, children }) {
  const [classes, Icon] = NOTICE_TONES[tone]
  return <div role={role} className={`flex items-start gap-2.5 rounded-lg border border-current/15 px-3.5 py-3 text-[13px] leading-5 ${classes}`}>
    <Icon size={17} aria-hidden="true" className="mt-px shrink-0" /><p>{children}</p>
  </div>
}

export function EmptyState({ children }) {
  return <p className="rounded-[10px] border border-dashed border-line bg-surface px-4 py-6 text-center text-[13px] text-muted">{children}</p>
}

function imageUrls(review) {
  const values = [review.review_img_urls, review.review_img_url].flatMap((value) => {
    if (Array.isArray(value)) return value
    if (typeof value !== 'string' || !value.trim()) return []
    try { const parsed = JSON.parse(value); if (Array.isArray(parsed)) return parsed } catch { /* Outscraper can provide a plain URL list. */ }
    return value.split(/[,\n]/)
  })
  return [...new Set(values.map((url) => typeof url === 'string' ? url.trim() : '').filter((url) => /^https?:\/\//i.test(url)))]
}

export function ReviewImages({ review }) {
  const urls = imageUrls(review)
  const [active, setActive] = useState(null)
  const [broken, setBroken] = useState(new Set())
  useEffect(() => {
    if (active === null) return undefined
    const old = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const key = (event) => { if (event.key === 'Escape') setActive(null); if (event.key === 'ArrowRight') setActive((i) => (i + 1) % urls.length); if (event.key === 'ArrowLeft') setActive((i) => (i + urls.length - 1) % urls.length) }
    window.addEventListener('keydown', key)
    return () => { document.body.style.overflow = old; window.removeEventListener('keydown', key) }
  }, [active, urls.length])
  if (!urls.length) return null
  return <>
    <div className={`mt-4 grid gap-2 ${urls.length === 1 ? 'grid-cols-1' : 'grid-cols-2 sm:grid-cols-3'}`}>
      {urls.map((url, i) => <button key={url} type="button" onClick={() => setActive(i)} aria-label={`Preview review image ${i + 1} of ${urls.length}`} className="group overflow-hidden rounded-md border border-line bg-subtle">
        {broken.has(url) ? <span className="flex aspect-[4/3] items-center justify-center text-xs text-muted">Image unavailable</span> : <img src={url} alt={`Photo attached to review${review.reviewer_name ? ` by ${review.reviewer_name}` : ''}, image ${i + 1}`} loading="lazy" onError={() => setBroken((old) => new Set(old).add(url))} className={`w-full object-cover transition group-hover:brightness-95 ${urls.length === 1 ? 'max-h-80 aspect-[16/9]' : 'aspect-[4/3]'}`} />}
      </button>)}
    </div>
    {active !== null && <div role="dialog" aria-modal="true" aria-label="Review image preview" onClick={() => setActive(null)} className="fixed inset-0 z-50 flex items-center justify-center bg-[#081720]/90 p-4">
      <button type="button" aria-label="Close image preview" onClick={() => setActive(null)} className="absolute right-4 top-4 rounded-full bg-white/10 px-4 py-2 text-white hover:bg-white/20">Close</button>
      {urls.length > 1 && <button type="button" aria-label="Previous image" onClick={(e) => { e.stopPropagation(); setActive((active + urls.length - 1) % urls.length) }} className="absolute left-4 rounded-full bg-white/10 p-3 text-white">←</button>}
      {broken.has(urls[active]) ? <p className="text-white">Image unavailable</p> : <img onClick={(e) => e.stopPropagation()} src={urls[active]} alt={`Review image ${active + 1} of ${urls.length}`} className="max-h-[85vh] max-w-[90vw] object-contain" />}
      {urls.length > 1 && <button type="button" aria-label="Next image" onClick={(e) => { e.stopPropagation(); setActive((active + 1) % urls.length) }} className="absolute right-4 rounded-full bg-white/10 p-3 text-white">→</button>}
    </div>}
  </>
}

export function Loadable({ state, children }) {
  if (state.error) return <Notice tone="error" role="alert">{state.error}</Notice>
  if (state.data === null) return <div role="status" aria-live="polite" className="flex min-h-32 items-center justify-center gap-2.5 text-[13px] text-muted"><span aria-hidden="true" className="size-4 animate-spin rounded-full border-2 border-line border-t-brand" />Loading…</div>
  return children(state.data)
}

export function SentimentTag({ sentiment, label }) {
  const s = sentimentOf(sentiment)
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${s.chip}`}>
      <span aria-hidden="true" className="size-1.5 rounded-full" style={{ background: s.color }} />
      {label ? `${label}: ` : ''}{s.label}
    </span>
  )
}

export function Points({ title, points }) {
  if (!points.length) return null
  return (
    <div>
      <h3 className="mb-2 text-xs font-bold text-brand">{title}</h3>
      <ul className="space-y-2 text-[13px] leading-6">
        {points.map((point, i) => (
          <li key={i}>
            {point.text}{' '}
            <a className="whitespace-nowrap font-semibold text-brand hover:underline" href={reviewsHref(point.review_ids)}>
              ({point.review_ids.length} {point.review_ids.length === 1 ? 'review' : 'reviews'})
            </a>
          </li>
        ))}
      </ul>
    </div>
  )
}
