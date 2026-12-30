import { useEffect, useState } from 'react'
import { ArrowDownRight, ArrowRight, CalendarDays, Search, SlidersHorizontal, Star, X } from 'lucide-react'
import { Card, EmptyState, Loadable, Notice, PageHeading, ReviewImages, SentimentTag } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { api } from '../services/api.js'
import { SENTIMENTS } from '../utils/sentiment.js'

const DIMENSIONS_REQUEST = api.dimensions
const FIELD = 'min-h-10 w-full min-w-0 rounded-lg border border-line bg-surface px-3 text-[12px] text-body outline-none transition focus:border-brand'
const LABEL = 'mb-1.5 block text-[10px] font-semibold uppercase tracking-[.08em] text-muted'

function DetailDrawer({ review, onClose }) {
  useEffect(() => {
    const oldOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKey = (event) => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => { document.body.style.overflow = oldOverflow; window.removeEventListener('keydown', onKey) }
  }, [onClose])

  const details = [
    ['Gym', review.gym_name],
    ['Reviewer ID', review.reviewer_id],
    ['Review ID', review.review_id],
    ['Review likes', review.review_likes],
    ['Source row', review.source_row],
  ].filter(([, value]) => value !== null && value !== undefined && value !== '')

  return <div className="fixed inset-0 z-[60] flex justify-end bg-[#101915]/45 backdrop-blur-[2px]" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
    <aside role="dialog" aria-modal="true" aria-label="Review details" className="flex h-full w-full max-w-[560px] flex-col bg-surface shadow-2xl">
      <header className="flex items-start gap-3 border-b border-line px-5 py-4">
        <div className="min-w-0 flex-1">
          <p className="text-[10px] font-semibold uppercase tracking-[.12em] text-brand">Review detail</p>
          <h2 className="mt-1 truncate text-[16px] font-semibold text-ink">{review.reviewer_name ?? 'Anonymous reviewer'}</h2>
          {review.review_date && <p className="mt-1 flex items-center gap-1.5 text-[11px] text-muted"><CalendarDays size={13} />{review.review_date}</p>}
        </div>
        <button type="button" aria-label="Close review details" onClick={onClose} className="grid size-9 shrink-0 place-items-center rounded-lg border border-line text-muted hover:bg-subtle hover:text-ink"><X size={16} /></button>
      </header>
      <div className="flex-1 space-y-5 overflow-y-auto p-5">
        <div className="flex flex-wrap items-center gap-2">
          {review.rating !== null && <span className="inline-flex items-center gap-1.5 rounded-md bg-warn-soft px-2.5 py-1.5 text-[11px] font-semibold text-warn"><Star size={13} className="fill-current" />{review.rating} of 5</span>}
          {review.has_text === false && <span className="rounded-md bg-subtle px-2.5 py-1.5 text-[10px] text-muted">Rating only</span>}
        </div>
        <section>
          <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[.1em] text-muted">Customer feedback</h3>
          {review.original_review ? <p className="whitespace-pre-wrap break-words rounded-xl border border-line bg-subtle/60 p-4 text-[13px] leading-6 text-body">{review.original_review}</p> : <p className="text-[12px] italic text-muted">No written review was provided.</p>}
        </section>
        {review.cleaned_review && review.cleaned_review !== review.original_review && <section>
          <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[.1em] text-muted">Processed text</h3>
          <p className="whitespace-pre-wrap break-words rounded-xl border border-line bg-subtle/60 p-4 text-[12px] leading-6 text-body">{review.cleaned_review}</p>
        </section>}
        {review.dimensions?.length > 0 && <section>
          <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[.1em] text-muted">Analyzed dimensions</h3>
          <div className="flex flex-wrap gap-1.5">{review.dimensions.map((dimension) => <SentimentTag key={dimension.name} sentiment={dimension.sentiment} label={dimension.name} />)}</div>
        </section>}
        {review.owner_response && <section>
          <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[.1em] text-muted">Owner response</h3>
          <p className="whitespace-pre-wrap break-words rounded-xl border border-brand/15 bg-brand-soft/60 p-4 text-[12px] leading-6 text-body">{review.owner_response}</p>
        </section>}
        <ReviewImages review={review} />
        {review.warnings?.length > 0 && <section>
          <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[.1em] text-muted">Data warnings</h3>
          <ul className="list-inside list-disc space-y-1 text-[11px] leading-5 text-warn">{review.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}</ul>
        </section>}
        {details.length > 0 && <dl className="grid grid-cols-2 gap-3 border-t border-line pt-4">
          {details.map(([label, value]) => <div key={label} className="min-w-0"><dt className="text-[9px] font-semibold uppercase tracking-[.1em] text-muted">{label}</dt><dd className="mt-1 break-all text-[11px] text-body">{value}</dd></div>)}
        </dl>}
        {/^https?:\/\//i.test(review.review_link ?? '') && <a className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-line px-3 text-[11px] font-semibold text-brand hover:bg-brand-soft" href={review.review_link} target="_blank" rel="noopener noreferrer">Open original review <ArrowRight size={14} /></a>}
      </div>
    </aside>
  </div>
}

function ReviewRow({ review, onOpen }) {
  const preview = review.original_review?.replace(/\s+/g, ' ').trim()
  return <button type="button" onClick={() => onOpen(review)} className="surface-card surface-card-interactive block w-full p-4 text-left sm:px-5">
    <span className="flex min-w-0 flex-wrap items-start justify-between gap-3">
      <span className="flex min-w-0 items-center gap-3">
        <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-soft text-[12px] font-semibold text-brand">{(review.reviewer_name ?? 'A').slice(0, 1).toUpperCase()}</span>
        <span className="min-w-0">
          <span className="block truncate text-[12px] font-semibold text-ink">{review.reviewer_name ?? 'Anonymous reviewer'}</span>
          <span className="mt-1 flex items-center gap-1.5 text-[10px] text-muted">{review.review_date && <><CalendarDays size={11} />{review.review_date}</>}</span>
        </span>
      </span>
      <span className="flex shrink-0 items-center gap-2">
        {review.rating !== null && <span className="inline-flex items-center gap-1 rounded-md bg-warn-soft px-2 py-1 text-[10px] font-semibold tabular-nums text-warn"><Star size={12} className="fill-current" />{review.rating}</span>}
        <ArrowDownRight size={15} aria-hidden="true" className="text-muted" />
      </span>
    </span>
    <span className="mt-3 block text-[12px] leading-5 text-body">
      {preview ? `${preview.slice(0, 260)}${preview.length > 260 ? '…' : ''}` : <i className="text-muted">Rating only, no written review.</i>}
    </span>
    {review.dimensions?.length > 0 && <span className="mt-3 flex flex-wrap gap-1.5">{review.dimensions.slice(0, 4).map((dimension) => <SentimentTag key={dimension.name} sentiment={dimension.sentiment} label={dimension.name} />)}{review.dimensions.length > 4 && <span className="rounded-md bg-subtle px-2 py-1 text-[10px] text-muted">+{review.dimensions.length - 4}</span>}</span>}
  </button>
}

export default function Reviews({ query }) {
  const initial = new URLSearchParams(query)
  const reviewIds = initial.getAll('review_id')
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState({ dimension: initial.get('dimension') ?? '' })
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters((current) => ((current.search ?? '') === search ? current : { ...current, search }))
      setPage(1)
    }, 300)
    return () => clearTimeout(timer)
  }, [search])

  const update = (name) => (event) => {
    setFilters((current) => ({ ...current, [name]: event.target.value }))
    setPage(1)
  }
  const params = { page, page_size: 20 }
  for (const [name, value] of Object.entries(filters)) if (value) params[name] = value
  if (reviewIds.length) params.review_id = reviewIds

  const state = useApi(api.reviews, params)
  const dimensions = useApi(DIMENSIONS_REQUEST)
  const hasFilters = Boolean(search || Object.values(filters).some(Boolean))

  return <div className="space-y-6">
    <PageHeading eyebrow="Voice of customer" title="Review explorer" description="Search and inspect customer feedback with its rating and analyzed dimensions." />
    <Card>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-[12px] font-semibold text-ink"><SlidersHorizontal size={15} className="text-brand" />Review filters</p>
        {hasFilters && <button type="button" className="inline-flex min-h-8 items-center gap-1.5 rounded-md px-2 text-[10px] font-semibold text-muted hover:bg-subtle hover:text-brand" onClick={() => { setSearch(''); setFilters({}); setPage(1) }}>Clear all <X size={13} /></button>}
      </div>
      <div className="relative mb-4">
        <Search size={15} aria-hidden="true" className="pointer-events-none absolute left-3 top-3 text-muted" />
        <input className={`${FIELD} pl-9`} type="search" placeholder="Search reviews or reviewer" aria-label="Search reviews" maxLength={200} value={search} onChange={(event) => setSearch(event.target.value)} />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <label><span className={LABEL}>Rating</span><select className={FIELD} aria-label="Filter by rating" value={filters.rating ?? ''} onChange={update('rating')}><option value="">All ratings</option>{[5, 4, 3, 2, 1].map((rating) => <option key={rating} value={rating}>{rating} star{rating > 1 ? 's' : ''}</option>)}</select></label>
        <label><span className={LABEL}>Sentiment</span><select className={FIELD} aria-label="Filter by sentiment" value={filters.sentiment ?? ''} onChange={update('sentiment')}><option value="">All sentiments</option>{SENTIMENTS.map((sentiment) => <option key={sentiment.key} value={sentiment.key}>{sentiment.label}</option>)}</select></label>
        <label><span className={LABEL}>Dimension</span><select className={FIELD} aria-label="Filter by dimension" value={filters.dimension ?? ''} onChange={update('dimension')}><option value="">All dimensions</option>{(dimensions.data ?? []).map((dimension) => <option key={dimension.name}>{dimension.name}</option>)}</select></label>
      </div>
    </Card>
    {reviewIds.length > 0 && <Notice tone="info">Showing {reviewIds.length === 1 ? 'the review' : `${reviewIds.length} cited reviews`}. <a className="font-semibold underline" href="#/reviews">Show all reviews</a></Notice>}

    <Loadable state={state}>{(data) => <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 px-1">
        <p className="text-[11px] font-medium text-ink">{data.total.toLocaleString()} {data.total === 1 ? 'review' : 'reviews'} <span className="font-normal text-muted">match your filters</span></p>
        {data.total_pages > 1 && <span className="text-[10px] text-muted">Page {page} of {data.total_pages}</span>}
      </div>
      {data.items.length ? <div className="space-y-2">{data.items.map((review) => <ReviewRow key={review.review_id} review={review} onOpen={setSelected} />)}</div> : <EmptyState>No reviews match these filters.</EmptyState>}
      {data.total_pages > 1 && <nav className="flex items-center justify-between rounded-xl border border-line bg-surface p-3" aria-label="Pagination">
        <button className="min-h-9 rounded-lg border border-line px-3 text-[11px] font-semibold text-body hover:bg-subtle disabled:opacity-40" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Previous</button>
        <span className="text-[10px] tabular-nums text-muted">Page {page} of {data.total_pages}</span>
        <button className="min-h-9 rounded-lg border border-line px-3 text-[11px] font-semibold text-body hover:bg-subtle disabled:opacity-40" disabled={page >= data.total_pages} onClick={() => setPage((value) => value + 1)}>Next</button>
      </nav>}
    </section>}</Loadable>
    {selected && <DetailDrawer review={selected} onClose={() => setSelected(null)} />}
  </div>
}
