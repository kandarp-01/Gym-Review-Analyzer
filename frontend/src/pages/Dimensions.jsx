import { useMemo, useState } from 'react'
import { Eye, Layers, Search, Tag, ThumbsDown, ThumbsUp } from 'lucide-react'
import { Card, EmptyState, Loadable, PageHeading, SectionHeading, SentimentTag } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { api } from '../services/api.js'
import { SENTIMENTS, reviewsHref } from '../utils/sentiment.js'

const GROUPS = [
  ['appreciated', 'Customers appreciate', ThumbsUp, 'positive'],
  ['complaints', 'Customers complain about', ThumbsDown, 'negative'],
  ['observations', 'Recurring observations', Eye, 'brand'],
  ['patterns', 'Patterns', Layers, 'brand'],
]

function DimensionCard({ dimension }) {
  const { distribution = {}, summary, review_count: reviewCount } = dimension
  const total = SENTIMENTS.reduce((sum, item) => sum + Number(distribution[item.key] ?? 0), 0)
  return <article className="surface-card overflow-hidden">
    <div className="grid gap-5 p-4 sm:p-5 lg:grid-cols-[minmax(0,1fr)_minmax(250px,.62fr)]">
      <div className="min-w-0">
        <div className="flex items-start gap-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-[10px] bg-brand-soft text-brand"><Tag size={17} /></span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <h2 className="text-[15px] font-semibold tracking-tight">{dimension.name}</h2>
              <span className="rounded-md bg-subtle px-2 py-1 text-[10px] font-medium text-muted">{reviewCount} {reviewCount === 1 ? 'review' : 'reviews'}</span>
            </div>
            <p className="mt-2 text-[12px] leading-5 text-muted">
              {reviewCount ? summary?.summary ?? 'No generated summary is available for this dimension.' : 'No reviews mention this dimension.'}
            </p>
          </div>
        </div>
        {total > 0 && <div className="mt-5">
          <div className="flex h-2 overflow-hidden rounded-full bg-page" aria-label="Sentiment distribution">
            {SENTIMENTS.map((sentiment) => {
              const count = Number(distribution[sentiment.key] ?? 0)
              return count > 0 ? <span key={sentiment.key} style={{ width: `${(count / total) * 100}%`, backgroundColor: sentiment.color }} /> : null
            })}
          </div>
          <ul className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-4">
            {SENTIMENTS.map((sentiment) => <li key={sentiment.key} className="flex items-center justify-between gap-2 text-[10px]">
              <span className="flex items-center gap-1.5 text-muted"><i className="size-1.5 rounded-full" style={{ backgroundColor: sentiment.color }} />{sentiment.label}</span>
              <strong className="tabular-nums text-ink">{distribution[sentiment.key] ?? 0}</strong>
            </li>)}
          </ul>
        </div>}
      </div>
      <div className="rounded-xl bg-subtle/75 p-4">
        <SectionHeading title="Sentiment balance" description={reviewCount ? 'Share of this dimension’s analyzed mentions' : 'No matching review data'} />
        {total ? <ul className="space-y-2.5">
          {SENTIMENTS.map((sentiment) => {
            const count = Number(distribution[sentiment.key] ?? 0)
            const percent = Math.round((count / total) * 100)
            return <li key={sentiment.key}>
              <div className="mb-1 flex items-center justify-between gap-2 text-[10px]">
                <span className="flex items-center gap-1.5 text-body"><i className="size-1.5 rounded-full" style={{ backgroundColor: sentiment.color }} />{sentiment.label}</span>
                <span className="tabular-nums text-muted">{percent}%</span>
              </div>
              <div className="h-1 overflow-hidden rounded-full bg-page"><span className="block h-full rounded-full" style={{ width: `${percent}%`, backgroundColor: sentiment.color }} /></div>
            </li>
          })}
        </ul> : <p className="text-[12px] text-muted">Sentiment distribution unavailable.</p>}
      </div>
    </div>

    {summary && <div className="border-t border-line px-4 sm:px-5">
      <details className="group py-3">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-3 text-[11px] font-semibold text-brand">
          <span>Explore themes and review evidence</span>
          <span aria-hidden="true" className="transition group-open:rotate-180">⌄</span>
        </summary>
        <div className="grid gap-5 pb-4 pt-4 xl:grid-cols-2">
          {GROUPS.map(([key, title, Icon, tone]) => {
            const points = summary[key] ?? []
            if (!points.length) return null
            return <section key={key} className="min-w-0">
              <header className="mb-2 flex items-center gap-2">
                <Icon size={14} aria-hidden="true" className={tone === 'positive' ? 'text-ok' : tone === 'negative' ? 'text-bad' : 'text-brand'} />
                <h3 className="text-[11px] font-semibold">{title}</h3>
                <span className="ml-auto text-[10px] text-muted">{points.length} themes</span>
              </header>
              <ul className="space-y-2">
                {points.map((point, index) => <li key={`${key}-${index}`} className="rounded-lg border border-line bg-surface p-3">
                  <p className="text-[12px] leading-5">{point.text}</p>
                  <a className="mt-2 inline-flex min-h-7 items-center gap-1 rounded-md bg-brand-soft px-2.5 text-[10px] font-semibold text-brand hover:bg-brand/15" href={reviewsHref(point.review_ids)}>{point.review_ids.length} {point.review_ids.length === 1 ? 'review' : 'reviews'} <span aria-hidden="true">↗</span></a>
                </li>)}
              </ul>
            </section>
          })}
          {dimension.examples?.length > 0 && <section className="min-w-0 xl:col-span-2">
            <h3 className="mb-2 text-[11px] font-semibold">Supporting review evidence</h3>
            <ul className="grid gap-2 md:grid-cols-2">
              {dimension.examples.map((example, index) => <li key={`${example.review_id}-${index}`} className="rounded-lg border border-line bg-surface p-3">
                <blockquote className="text-[11px] leading-5 text-body">“{example.evidence}”</blockquote>
                <div className="mt-2 flex flex-wrap items-center gap-2"><SentimentTag sentiment={example.sentiment} /><a className="text-[10px] font-semibold text-brand hover:underline" href={reviewsHref([example.review_id])}>Open review ↗</a></div>
              </li>)}
            </ul>
          </section>}
        </div>
      </details>
    </div>}
  </article>
}

export default function Dimensions() {
  const state = useApi(api.dimensions)
  const [query, setQuery] = useState('')
  const filtered = useMemo(() => (state.data ?? []).filter((dimension) => dimension.name.toLowerCase().includes(query.trim().toLowerCase())), [state.data, query])
  return <div className="space-y-6">
    <PageHeading eyebrow="Customer themes" title="Dimension analysis" description="Explore sentiment, summaries, recurring themes, and cited evidence across experience areas." />
    <Loadable state={state}>{(dimensions) => <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[11px] text-muted">{filtered.length} of {dimensions.length} dimensions</p>
        <label className="relative block w-full sm:max-w-[270px]">
          <Search size={15} aria-hidden="true" className="absolute left-3 top-2.5 text-muted" />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Find a dimension" aria-label="Search dimensions" className="min-h-9 w-full rounded-lg border border-line bg-surface pl-9 pr-3 text-[11px] outline-none focus:border-brand" />
        </label>
      </div>
      {filtered.length ? <div className="space-y-3">{filtered.map((dimension) => <DimensionCard key={dimension.name} dimension={dimension} />)}</div> : <EmptyState>No dimensions match this search.</EmptyState>}
    </>}</Loadable>
  </div>
}
