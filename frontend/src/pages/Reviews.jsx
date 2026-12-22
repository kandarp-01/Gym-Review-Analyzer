import { useEffect, useState } from 'react'
import { ArrowRight, Search, SlidersHorizontal, Star, MessageSquareText, X } from 'lucide-react'
import { Card, EmptyState, Loadable, Notice, PageHeading, ReviewImages, SentimentTag } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { api } from '../services/api.js'
import { SENTIMENTS } from '../utils/sentiment.js'

const DIMENSIONS_REQUEST = api.dimensions
const field = 'min-h-10 w-full min-w-0 rounded-md border border-line bg-surface px-3 text-[13px] text-body hover:border-brand/50'
const button = 'min-h-10 rounded-md border border-line bg-surface px-3.5 text-[13px] font-semibold text-brand enabled:hover:bg-subtle disabled:opacity-40'
const caption = 'mb-1 block text-[11px] font-semibold text-muted'

export default function Reviews({ query }) {
  const initial = new URLSearchParams(query)
  const reviewIds = initial.getAll('review_id')
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState({ dimension: initial.get('dimension') ?? '' })
  const [page, setPage] = useState(1)

  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters((f) => ((f.search ?? '') === search ? f : { ...f, search }))
      setPage(1)
    }, 300)
    return () => clearTimeout(timer)
  }, [search])

  const update = (name) => (event) => {
    setFilters({ ...filters, [name]: event.target.value })
    setPage(1)
  }

  const params = { page, page_size: 20 }
  for (const [name, value] of Object.entries(filters)) if (value) params[name] = value
  if (reviewIds.length) params.review_id = reviewIds

  const state = useApi(api.reviews, params)
  const dimensions = useApi(DIMENSIONS_REQUEST)

  return (
    <div className="space-y-7">
      <PageHeading eyebrow="Voice of customer" title="Review explorer" description="Search, filter, and inspect customer reviews and attached photos." />
      <Card>
        <div className="mb-3 flex items-center justify-between gap-3"><p className="flex items-center gap-2 text-[13px] font-semibold text-brand"><SlidersHorizontal size={16} aria-hidden="true" />Find a review</p>{(search || Object.values(filters).some(Boolean)) && <button type="button" className="inline-flex min-h-8 items-center gap-1 rounded-md px-2 text-xs font-semibold text-muted hover:bg-subtle hover:text-brand" onClick={() => { setSearch(''); setFilters({}); setPage(1) }}>Clear filters <X size={13} aria-hidden="true" /></button>}</div>
        <div className="relative mb-3">
          <Search size={16} aria-hidden="true" className="pointer-events-none absolute left-3 top-3 text-muted" />
          <input className={`${field} pl-9`} type="search" placeholder="Search reviews or reviewer" aria-label="Search reviews" maxLength={200} value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="grid gap-2.5 sm:grid-cols-3">
          <label><span className={caption}>Rating</span>
            <select className={field} aria-label="Filter by rating" value={filters.rating ?? ''} onChange={update('rating')}>
              <option value="">All ratings</option>
              {[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n} star</option>)}
            </select>
          </label>
          <label><span className={caption}>Sentiment</span>
            <select className={field} aria-label="Filter by sentiment" value={filters.sentiment ?? ''} onChange={update('sentiment')}>
              <option value="">All sentiments</option>
              {SENTIMENTS.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
            </select>
          </label>
          <label><span className={caption}>Dimension</span>
            <select className={field} aria-label="Filter by dimension" value={filters.dimension} onChange={update('dimension')}>
              <option value="">All dimensions</option>
              {(dimensions.data ?? []).map((d) => <option key={d.name}>{d.name}</option>)}
            </select>
          </label>
        </div>
      </Card>
      {reviewIds.length > 0 && (
        <Notice tone="info">
          Showing the {reviewIds.length === 1 ? 'review' : `${reviewIds.length} reviews`} cited.{' '}
          <a className="font-semibold underline" href="#/reviews">Show all reviews</a>
        </Notice>
      )}
      <Loadable state={state}>
        {(data) => (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-3 rounded-lg border border-line bg-subtle/50 px-3.5 py-2.5"><p className="flex items-center gap-2 text-xs font-semibold text-ink"><MessageSquareText size={15} className="text-brand" aria-hidden="true" />{data.total} {data.total === 1 ? 'review' : 'reviews'} found</p>{data.total_pages > 1 && <span className="text-[11px] text-muted">Page {page} of {data.total_pages}</span>}</div>
            {data.items.length === 0 && <EmptyState>No reviews match these filters.</EmptyState>}
            {data.items.map((review) => (
              <Card key={review.review_id}>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <span aria-hidden="true" className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-soft text-sm font-bold text-brand">{(review.reviewer_name ?? 'Anonymous').slice(0, 1).toUpperCase()}</span>
                    <div className="min-w-0">
                      <p className="break-words text-[13px] font-bold text-ink">{review.reviewer_name ?? 'Anonymous'}</p>
                      {review.review_date && <p className="text-[11px] text-muted">{review.review_date}</p>}
                    </div>
                  </div>
                  {review.rating !== null && <span role="img" className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-warn-soft px-2.5 py-1 text-[11px] font-bold text-warn" aria-label={`${review.rating} out of 5 stars`}><Star size={13} aria-hidden="true" className="fill-current" />{review.rating}.0</span>}
                </div>
                <div className="pt-0.5 sm:pl-[42px]">
                  {review.original_review
                    ? <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-7">{review.original_review}</p>
                    : <p className="mt-3 text-[13px] italic text-muted">Rating only, no written review.</p>}
                  <ReviewImages review={review} />
                  {review.dimensions.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {review.dimensions.map((d) => <SentimentTag key={d.name} sentiment={d.sentiment} label={d.name} />)}
                    </div>
                  )}
                  {review.owner_response && (
                    <p className="mt-3 whitespace-pre-wrap break-words rounded-lg border border-brand/20 bg-subtle p-3 text-xs leading-5"><span className="font-bold text-brand">Owner response: </span>{review.owner_response}</p>
                  )}
                  {/^https?:\/\//i.test(review.review_link ?? '') && (
                    <div className="mt-3 flex justify-end border-t border-line pt-2.5">
                      <a className="flex items-center gap-1 text-xs font-semibold text-brand hover:underline" href={review.review_link} target="_blank" rel="noopener noreferrer">Source<ArrowRight size={13} aria-hidden="true" /></a>
                    </div>
                  )}
                </div>
              </Card>
            ))}
            {data.total_pages > 1 && (
              <nav className="flex items-center justify-between rounded-lg border border-line bg-surface p-3" aria-label="Pagination">
                <button className={button} disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
                <span className="text-xs text-muted">Page {page} of {data.total_pages}</span>
                <button className={button} disabled={page >= data.total_pages} onClick={() => setPage(page + 1)}>Next</button>
              </nav>
            )}
          </div>
        )}
      </Loadable>
    </div>
  )
}
