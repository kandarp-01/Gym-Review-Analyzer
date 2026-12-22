import { Sparkles, ThumbsUp, ThumbsDown, MessageCircle, Lightbulb, Activity, CircleDot } from 'lucide-react'
import { Card, EmptyState, Loadable, Notice, PageHeading } from '../components/ui.jsx'
import { reviewsHref } from '../utils/sentiment.js'
import { useEffect } from 'react'
import { useApi, useLatestRun } from '../hooks/useApi.js'
import { api } from '../services/api.js'

const SECTIONS = [
  ['strengths', 'Key strengths'],
  ['weaknesses', 'Key weaknesses'],
  ['frequent_complaints', 'Frequent complaints'],
  ['improvement_areas', 'Areas needing improvement'],
  ['satisfaction_patterns', 'Satisfaction patterns'],
  ['recommendations', 'Recommendations'],
]

const CONFIG = {
  strengths: { icon: ThumbsUp, tone: 'positive', label: 'Positive theme' },
  weaknesses: { icon: ThumbsDown, tone: 'negative', label: 'Needs attention' },
  frequent_complaints: { icon: MessageCircle, tone: 'negative', label: 'Customer voice' },
  improvement_areas: { icon: Activity, tone: 'warm', label: 'Opportunity' },
  satisfaction_patterns: { icon: CircleDot, tone: 'positive', label: 'Pattern' },
  recommendations: { icon: Lightbulb, tone: 'brand', label: 'Action' },
}

function InsightCard({ point, kind, index }) {
  const config = CONFIG[kind]
  const Icon = config.icon
  const opening = point.text.split(/[.!?\n]/)[0].trim()
  const heading = opening.length > 4 && opening.length <= 58 ? opening : `Insight ${index + 1}`
  const count = point.review_ids.length
  return <article className="min-w-0 rounded-lg border border-line bg-surface p-4 shadow-sm">
    <div className="flex min-w-0 items-start gap-3">
      <span className={`grid size-8 shrink-0 place-items-center rounded-lg ${config.tone === 'positive' ? 'bg-ok-soft text-ok' : config.tone === 'negative' ? 'bg-bad-soft text-bad' : config.tone === 'warm' ? 'bg-warn-soft text-warn' : 'bg-brand-soft text-brand'}`}><Icon size={16} aria-hidden="true" /></span>
      <div className="min-w-0 flex-1"><div className="flex flex-wrap items-start justify-between gap-2"><h3 className="text-sm font-semibold leading-5">{heading}</h3><span className="text-[10px] font-bold uppercase tracking-wide text-muted">{config.label}</span></div>
        <p className="mt-2 break-words text-[13px] leading-6 text-body">{point.text}</p>
        <a className="mt-3 inline-flex min-h-9 items-center rounded-full border border-brand/20 bg-brand-soft px-3 text-xs font-semibold text-brand transition hover:border-brand/40 hover:bg-brand/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand" href={reviewsHref(point.review_ids)} aria-label={`View ${count} ${count === 1 ? 'review' : 'reviews'} for ${heading}`}>{count} {count === 1 ? 'review' : 'reviews'} <span className="ml-1" aria-hidden="true">↗</span></a>
      </div>
    </div>
  </article>
}

function ReportSection({ sectionKey, title, points }) {
  return <section className="min-w-0 rounded-xl border border-line bg-subtle/50 p-4 sm:p-5">
    <header className="mb-4 flex items-center justify-between gap-3"><h2 className="text-base font-semibold tracking-tight">{title}</h2><span className="rounded-full bg-surface px-2.5 py-1 text-xs font-semibold text-muted">{points.length} insights</span></header>
    <div className="grid gap-3">{points.map((point, index) => <InsightCard key={`${sectionKey}-${index}`} point={point} kind={sectionKey} index={index} />)}</div>
  </section>
}

export default function Report() {
  const state = useApi(api.report)
  const latest = useLatestRun()
  useEffect(() => { if (latest.revision) state.refresh() }, [latest.revision])
  return (
    <Loadable state={state}>
      {({ report }) =>
        report ? (
          <div className="space-y-7">
            <PageHeading eyebrow="Executive report" title="Customer experience report" description="Evidence-backed themes and recommendations from customer feedback." />
            {latest.data?.execution?.state === 'failed' && <Notice tone="error">Latest run failed; this is the last successfully generated report.</Notice>}
            {latest.data?.run?.completeness?.status === 'partial' && <Notice>Latest analysis completed with partial results.</Notice>}
            <Card title="Overall customer perception" tone="tinted">
              <div className="flex gap-3">
                <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-brand-soft text-brand"><Sparkles size={17} aria-hidden="true" /></span>
                <p className="text-sm leading-7">{report.perception}</p>
              </div>
            </Card>
            <div className="grid items-start gap-4 xl:grid-cols-2">
              {SECTIONS.filter(([key]) => report[key].length).map(([key, title]) => (
                <ReportSection key={key} sectionKey={key} title={title} points={report[key]} />
              ))}
            </div>
          </div>
        ) : (
          <EmptyState>No overall report is available for this analysis.</EmptyState>
        )
      }
    </Loadable>
  )
}
