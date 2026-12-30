import { useEffect } from 'react'
import { ArrowUpRight, MessageSquareText, Star, ThumbsDown, ThumbsUp } from 'lucide-react'
import { DimensionSentimentChart, RatingChart, SentimentDonut } from '../components/Charts.jsx'
import { Card, EmptyState, Loadable, Notice, PageHeading, SectionHeading, StatCard } from '../components/ui.jsx'
import { useApi, useLatestRun } from '../hooks/useApi.js'
import { api } from '../services/api.js'

function DimensionRanking({ title, items, tone, metric }) {
  const label = tone === 'positive' ? 'Positive mentions' : 'Negative mentions'
  return <section className="min-w-0">
    <SectionHeading title={title} description={label} />
    {items.length ? <ol className="space-y-3">
      {items.map((item, index) => {
        const share = item.review_count ? Math.min(100, (item.count / item.review_count) * 100) : 0
        return <li key={item.name} className="min-w-0">
          <div className="flex items-center gap-3">
            <span className={`grid size-7 shrink-0 place-items-center rounded-lg text-[11px] font-semibold ${tone === 'positive' ? 'bg-ok-soft text-ok' : 'bg-bad-soft text-bad'}`}>{String(index + 1).padStart(2, '0')}</span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-2">
                <a className="truncate text-[12px] font-medium text-ink hover:text-brand hover:underline" href={`#/reviews?${new URLSearchParams({ dimension: item.name, sentiment: tone === 'positive' ? 'positive' : 'negative' })}`}>{item.name}</a>
                <span className="shrink-0 text-[10px] tabular-nums text-muted">{item.count} / {item.review_count}</span>
              </div>
              <div className="mt-2 h-1 overflow-hidden rounded-full bg-page" aria-label={`${share.toFixed(0)}% ${tone} mentions`}>
                <div className={`h-full rounded-full ${tone === 'positive' ? 'bg-ok' : 'bg-bad'}`} style={{ width: `${share}%` }} />
              </div>
            </div>
          </div>
        </li>
      })}
    </ol> : <EmptyState>No {metric} dimensions are available.</EmptyState>}
  </section>
}

export default function Dashboard() {
  const overview = useApi(api.overview)
  const dimensions = useApi(api.dimensions)
  const latest = useLatestRun()
  useEffect(() => { if (latest.revision) { overview.refresh(); dimensions.refresh() } }, [latest.revision])

  return <Loadable state={overview}>
    {(o) => <div className="space-y-7">
      <PageHeading eyebrow="At a glance" title={o.gym_name ? `${o.gym_name} performance` : 'Gym performance'} description="Customer ratings and analyzed sentiment, grounded in your current review data." action={
        <a href="#/analytics" className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-line bg-surface px-3 text-[11px] font-semibold text-body transition hover:border-brand/40 hover:text-brand">Explore analytics <ArrowUpRight size={14} /></a>
      } />
      {latest.data?.run?.completeness?.status === 'partial' && <Notice>Latest run completed with partial analysis. Some processing or summaries failed.</Notice>}
      {latest.data?.execution?.state === 'failed' && <Notice tone="error">The latest analysis run failed. The analysis shown below is the last successful analysis.</Notice>}
      {o.stale && <Notice>Reviews were reprocessed after this analysis was generated. Run the analysis again to refresh it.</Notice>}
      {(o.failed_reviews > 0 || o.failed_summaries.length > 0) && <Notice>This analysis is incomplete: {o.failed_reviews} review(s) could not be analyzed{o.failed_summaries.length > 0 && `, and these summaries failed: ${o.failed_summaries.join(', ')}`}.</Notice>}

      <section aria-label="Key metrics" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total reviews" value={o.total_reviews.toLocaleString()} note={`${o.reviews_with_text.toLocaleString()} with written feedback`} Icon={MessageSquareText} tone="info" />
        <StatCard label="Average rating" value={o.average_rating === null ? '—' : `${Number(o.average_rating).toFixed(2)}`} note="out of 5 stars" Icon={Star} tone="warm" />
        <StatCard label="Positive sentiment" value={`${o.sentiment.positive.percent}%`} note={`${o.sentiment.positive.count.toLocaleString()} dimension mentions`} Icon={ThumbsUp} tone="positive" />
        <StatCard label="Negative sentiment" value={`${o.sentiment.negative.percent}%`} note={`${o.sentiment.negative.count.toLocaleString()} dimension mentions`} Icon={ThumbsDown} tone="negative" />
      </section>

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.3fr)_minmax(330px,.7fr)]">
        <Card>
          <SectionHeading title="Sentiment by experience area" description="Mention counts by dimension and sentiment." />
          <Loadable state={dimensions}>{(data) => <DimensionSentimentChart dimensions={data} />}</Loadable>
        </Card>
        <Card>
          <SectionHeading title="Sentiment mix" description={`Across ${o.total_mentions.toLocaleString()} analyzed dimension mentions.`} />
          <SentimentDonut sentiment={o.sentiment} />
        </Card>
      </div>

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(300px,.8fr)_minmax(0,1.2fr)]">
        <Card>
          <SectionHeading title="Rating distribution" description="Review count by submitted star rating." />
          <RatingChart data={o.rating_distribution} height={230} />
        </Card>
        <Card>
          <div className="grid gap-6 sm:grid-cols-2">
            <DimensionRanking title="Most appreciated" items={o.most_appreciated} tone="positive" metric="positive" />
            <DimensionRanking title="Most criticized" items={o.most_criticized} tone="negative" metric="negative" />
          </div>
        </Card>
      </div>

      <p className="text-[10px] text-muted">Generated {new Date(o.generated_at).toLocaleString()} · {o.model}{o.gym_name ? ` · ${o.gym_name}` : ''}</p>
    </div>}
  </Loadable>
}
