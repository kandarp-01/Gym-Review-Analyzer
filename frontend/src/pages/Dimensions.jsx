import { Sparkles, Tag, ThumbsUp, ThumbsDown, Eye, Layers } from 'lucide-react'
import { Card, Loadable, PageHeading, SentimentTag } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { api } from '../services/api.js'
import { SENTIMENTS, reviewsHref } from '../utils/sentiment.js'

function Dimension({ d }) {
  const themeGroups = [
    ['appreciated', 'Customers appreciate', ThumbsUp, 'positive'],
    ['complaints', 'Customers complain about', ThumbsDown, 'negative'],
    ['observations', 'Recurring observations', Eye, 'brand'],
    ['patterns', 'Patterns', Layers, 'brand'],
  ]
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2.5">
        <span className="grid size-7 shrink-0 place-items-center rounded-[7px] bg-brand-soft text-brand"><Tag size={15} aria-hidden="true" /></span>
        <h2 className="min-w-0 flex-1 break-words text-[15px] font-semibold tracking-tight">{d.name}</h2>
        <span className="rounded-full bg-subtle px-2.5 py-1 text-[11px] font-semibold text-muted">{d.review_count} {d.review_count === 1 ? 'review' : 'reviews'}</span>
      </div>
      {d.review_count === 0 ? (
        <p className="mt-3 text-[13px] text-muted">No reviews mention this dimension.</p>
      ) : (
        <div className="mt-3.5 space-y-4">
          <div>
            <div aria-hidden="true" className="flex h-1.5 gap-0.5 overflow-hidden rounded-full">
              {SENTIMENTS.filter((s) => d.distribution[s.key]).map((s) => (
                <span key={s.key} style={{ flexGrow: d.distribution[s.key], background: s.color }} />
              ))}
            </div>
            <ul className="mt-2.5 grid grid-cols-2 divide-x divide-y divide-line overflow-hidden rounded-lg border border-line sm:grid-cols-4 sm:divide-y-0">
              {SENTIMENTS.map((s) => (
                <li key={s.key} className="flex min-w-0 flex-col px-2 py-2 sm:px-3">
                  <span className="flex items-center gap-1.5 text-[11px] text-muted"><span aria-hidden="true" className="size-1.5 shrink-0 rounded-full max-sm:hidden" style={{ background: s.color }} />{s.label}</span>
                  <strong className="text-lg font-bold text-ink">{d.distribution[s.key]}</strong>
                </li>
              ))}
            </ul>
          </div>
          {d.summary ? (
            <>
            <div className="flex gap-3 rounded-[10px] border border-brand/20 bg-subtle p-3.5">
              <Sparkles size={16} aria-hidden="true" className="mt-1 shrink-0 text-brand" />
              <div><p className="mb-1 text-[10px] font-bold uppercase tracking-wider text-brand">Dimension takeaway</p><p className="break-words text-[13px] leading-6">{d.summary.summary}</p></div>
            </div>
              <div className="grid gap-4">
                {themeGroups.map(([key, title, Icon, tone]) => {
                  const points = d.summary[key] ?? []
                  if (!points.length) return null
                  return <section key={key} className="min-w-0"><header className="mb-2 flex items-center justify-between gap-2"><h3 className="flex items-center gap-2 text-xs font-bold"><Icon size={14} aria-hidden="true" className={tone === 'positive' ? 'text-ok' : tone === 'negative' ? 'text-bad' : 'text-brand'} />{title}</h3><span className="text-[11px] text-muted">{points.length} themes</span></header><div className="grid gap-2 sm:grid-cols-2">{points.map((point, i) => <article key={`${key}-${i}`} className="min-w-0 rounded-lg border border-line bg-surface p-3"><p className="break-words text-[13px] leading-5">{point.text}</p><a className="mt-2 inline-flex min-h-8 items-center rounded-full border border-brand/20 bg-brand-soft px-3 text-xs font-semibold text-brand hover:border-brand/40 hover:bg-brand/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand" href={reviewsHref(point.review_ids)}>{point.review_ids.length} {point.review_ids.length === 1 ? 'review' : 'reviews'} <span aria-hidden="true" className="ml-1">↗</span></a></article>)}</div></section>
                })}
              </div>
            </>
          ) : (
            <p className="text-[13px] text-muted">No summary is available for this dimension.</p>
          )}
          <details>
            <summary className="cursor-pointer text-[13px] font-semibold text-brand">Supporting review examples</summary>
            <ul className="mt-2 space-y-2">
              {d.examples.map((e, i) => (
                <li key={i} className="rounded-lg border border-line bg-surface p-3 text-[13px] leading-6">
                  <blockquote>“{e.evidence}”</blockquote>
                  <div className="mt-2 flex flex-wrap items-center gap-3">
                    <SentimentTag sentiment={e.sentiment} />
                    <a className="inline-flex min-h-8 items-center rounded-full border border-brand/20 bg-brand-soft px-3 text-xs font-semibold text-brand hover:border-brand/40 hover:bg-brand/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand" href={reviewsHref([e.review_id])}>Read full review <span aria-hidden="true" className="ml-1">↗</span></a>
                  </div>
                </li>
              ))}
            </ul>
          </details>
        </div>
      )}
    </Card>
  )
}

export default function Dimensions() {
  const state = useApi(api.dimensions)
  return (
    <Loadable state={state}>
      {(dimensions) => (
        <div className="space-y-7"><PageHeading eyebrow="What customers mention" title="Dimension analysis" description="Sentiment, themes, and cited review evidence by experience area." /><div className="grid items-start gap-3 lg:grid-cols-2">
          {dimensions.map((d) => <Dimension key={d.name} d={d} />)}
        </div></div>
      )}
    </Loadable>
  )
}
