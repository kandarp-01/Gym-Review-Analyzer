import { DimensionSentimentChart, RatingChart } from '../components/Charts.jsx'
import { useEffect } from 'react'
import { MessageSquareText, Star, ThumbsDown, ThumbsUp } from 'lucide-react'
import { Card, EmptyState, Loadable, Notice, PageHeading } from '../components/ui.jsx'
import { useApi, useLatestRun } from '../hooks/useApi.js'
import { api } from '../services/api.js'

function Stat({ label, value, note, Icon, tone }) {
  return (
    <Card>
      <div className="flex items-start gap-3">
        <span className={`grid size-8 shrink-0 place-items-center rounded-lg ${tone}`}><Icon size={17} aria-hidden="true" /></span>
        <div className="min-w-0">
          <p className="text-[10px] font-bold uppercase tracking-[.09em] text-muted">{label}</p>
          <p className="mt-1 text-[25px] font-bold leading-tight tracking-tight text-ink">{value}</p>
          {note && <p className="mt-1 text-[11px] text-muted">{note}</p>}
        </div>
      </div>
    </Card>
  )
}

function Ranking({ title, items, noun }) {
  const positive = noun === 'positive'
  return (
    <Card>
      <div className="mb-3 flex items-center justify-between gap-3"><div><h2 className="text-[15px] font-semibold tracking-tight">{title}</h2><p className="mt-0.5 text-[11px] text-muted">Share of analyzed dimension mentions</p></div><span className={`rounded-full px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide ${positive ? 'bg-ok-soft text-ok' : 'bg-bad-soft text-bad'}`}>{positive ? 'Strengths' : 'Watchlist'}</span></div>
      {items.length === 0 && <EmptyState>None found.</EmptyState>}
      <ol className="space-y-3 text-[13px]">
        {items.map((d) => {
          const share = d.review_count ? Math.min(100, (d.count / d.review_count) * 100) : 0
          return <li key={d.name} className="min-w-0">
            <div className="flex items-baseline justify-between gap-3"><a className="min-w-0 break-words font-semibold text-ink hover:text-brand hover:underline" href={'#/reviews?' + new URLSearchParams({ dimension: d.name })}>{d.name}</a><span className="shrink-0 text-[11px] tabular-nums text-muted">{d.count} / {d.review_count}</span></div>
            <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-subtle" aria-label={`${share.toFixed(0)}% ${noun}`}><div className={`h-full rounded-full ${positive ? 'bg-ok' : 'bg-bad'}`} style={{ width: `${share}%` }} /></div>
          </li>
        })}
      </ol>
    </Card>
  )
}

export default function Dashboard() {
  const overview = useApi(api.overview)
  const dimensions = useApi(api.dimensions)
  const latest = useLatestRun()
  useEffect(() => { if (latest.revision) { overview.refresh(); dimensions.refresh() } }, [latest.revision])
  return (
    <Loadable state={overview}>
      {(o) => (
        <div className="space-y-7">
          <PageHeading eyebrow="Overview" title="Gym performance" description="A clear view of customer sentiment and experience." />
          {latest.data?.run?.completeness?.status === 'partial' && <Notice>Latest run completed with partial analysis. Some processing or summaries failed.</Notice>}
          {latest.data?.execution?.state === 'failed' && <Notice tone="error">The latest analysis run failed. The analysis shown below is the last successful analysis.</Notice>}
          {o.stale && (
            <Notice>
              Reviews were reprocessed after this analysis was generated. Run the analysis again to refresh it.
            </Notice>
          )}
          {(o.failed_reviews > 0 || o.failed_summaries.length > 0) && (
            <Notice>
              This analysis is incomplete: {o.failed_reviews} review(s) could not be analyzed
              {o.failed_summaries.length > 0 && `, and these summaries failed: ${o.failed_summaries.join(', ')}`}.
            </Notice>
          )}
          <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
            <Stat label="Total reviews" Icon={MessageSquareText} tone="bg-info-soft text-info" value={o.total_reviews} note={`${o.reviews_with_text} with written text`} />
            <Stat label="Average rating" Icon={Star} tone="bg-warn-soft text-warn" value={o.average_rating ?? '–'} note="out of 5" />
            <Stat label="Positive" Icon={ThumbsUp} tone="bg-ok-soft text-ok" value={`${o.sentiment.positive.percent}%`} note={`${o.sentiment.positive.count} of ${o.total_mentions} dimension mentions`} />
            <Stat label="Negative" Icon={ThumbsDown} tone="bg-bad-soft text-bad" value={`${o.sentiment.negative.percent}%`} note={`${o.sentiment.negative.count} of ${o.total_mentions} dimension mentions`} />
          </div>
          <div className="grid items-start gap-3 xl:grid-cols-2">
            <Ranking title="Most appreciated" items={o.most_appreciated} noun="positive" />
            <Ranking title="Most criticized" items={o.most_criticized} noun="negative" />
          </div>
          <div className="grid items-start gap-3 xl:grid-cols-[minmax(0,1.5fr)_minmax(280px,1fr)]">
          <Card title="Sentiment by dimension">
            <p className="-mt-2 mb-3 text-[11px] text-muted">Distribution of positive, neutral, mixed, and negative mentions</p>
            <Loadable state={dimensions}>{(d) => <DimensionSentimentChart dimensions={d} />}</Loadable>
          </Card>
          <Card title="Star ratings">
            <p className="-mt-2 mb-3 text-[11px] text-muted">Review volume by submitted star rating</p>
            <RatingChart data={o.rating_distribution} />
          </Card>
          </div>
          <p className="text-[11px] text-muted">
            Generated {new Date(o.generated_at).toLocaleString()} with {o.model}
          </p>
        </div>
      )}
    </Loadable>
  )
}
