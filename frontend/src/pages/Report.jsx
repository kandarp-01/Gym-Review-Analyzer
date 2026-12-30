import { useEffect } from 'react'
import { Activity, CircleDot, Lightbulb, MessageCircle, Sparkles, ThumbsDown, ThumbsUp } from 'lucide-react'
import { Card, EmptyState, Loadable, Notice, PageHeading, SectionHeading } from '../components/ui.jsx'
import { reviewsHref } from '../utils/sentiment.js'
import { useApi, useLatestRun } from '../hooks/useApi.js'
import { api } from '../services/api.js'

const SECTIONS = [
  ['strengths', 'Key strengths', 'Positive themes', ThumbsUp, 'positive'],
  ['weaknesses', 'Key weaknesses', 'Needs attention', ThumbsDown, 'negative'],
  ['frequent_complaints', 'Frequent complaints', 'Customer voice', MessageCircle, 'negative'],
  ['improvement_areas', 'Areas needing improvement', 'Opportunities', Activity, 'warm'],
  ['satisfaction_patterns', 'Satisfaction patterns', 'Observed patterns', CircleDot, 'brand'],
  ['recommendations', 'Recommendations', 'Suggested actions', Lightbulb, 'brand'],
]

const TONES = {
  positive: 'bg-ok-soft text-ok border-ok/15',
  negative: 'bg-bad-soft text-bad border-bad/15',
  warm: 'bg-warn-soft text-warn border-warn/15',
  brand: 'bg-brand-soft text-brand border-brand/15',
}

function Insight({ point, index, tone }) {
  const count = point.review_ids?.length ?? 0
  return <article className="rounded-xl border border-line bg-surface p-4">
    <div className="flex items-start gap-3">
      <span className={`grid size-7 shrink-0 place-items-center rounded-lg border text-[10px] font-semibold ${TONES[tone]}`}>{String(index + 1).padStart(2, '0')}</span>
      <div className="min-w-0 flex-1">
        <p className="whitespace-pre-wrap break-words text-[12px] leading-6 text-body">{point.text}</p>
        {count > 0 && <a className="mt-3 inline-flex min-h-7 items-center gap-1.5 rounded-md border border-line px-2.5 text-[10px] font-semibold text-brand transition hover:border-brand/40 hover:bg-brand-soft" href={reviewsHref(point.review_ids)}>{count} cited {count === 1 ? 'review' : 'reviews'} <span aria-hidden="true">↗</span></a>}
      </div>
    </div>
  </article>
}

function ReportSection({ section, points }) {
  const [key, title, label, Icon, tone] = section
  return <Card className="h-full">
    <header className="mb-4 flex items-start gap-3">
      <span className={`grid size-9 shrink-0 place-items-center rounded-[10px] ${TONES[tone]}`}><Icon size={17} aria-hidden="true" /></span>
      <div className="min-w-0 flex-1">
        <h2 className="text-[13px] font-semibold">{title}</h2>
        <p className="mt-1 text-[10px] text-muted">{label}</p>
      </div>
      <span className="rounded-md bg-subtle px-2 py-1 text-[10px] font-medium tabular-nums text-muted">{points.length}</span>
    </header>
    {points.length ? <div className="space-y-2.5">{points.map((point, index) => <Insight key={`${key}-${index}`} point={point} index={index} tone={tone} />)}</div> : <EmptyState>No findings were generated for this section.</EmptyState>}
  </Card>
}

export default function Report() {
  const state = useApi(api.report)
  const latest = useLatestRun()
  useEffect(() => { if (latest.revision) state.refresh() }, [latest.revision])
  return <Loadable state={state}>
    {({ report }) => report ? <div className="space-y-6">
      <PageHeading eyebrow="Analysis report" title="Customer experience report" description="Every finding is linked to the review evidence used by the analysis." />
      {latest.data?.execution?.state === 'failed' && <Notice tone="error">Latest run failed; this is the last successfully generated report.</Notice>}
      {latest.data?.run?.completeness?.status === 'partial' && <Notice>Latest analysis completed with partial results.</Notice>}
      <Card tone="tinted">
        <div className="flex items-start gap-3.5">
          <span className="grid size-9 shrink-0 place-items-center rounded-[10px] bg-brand-soft text-brand"><Sparkles size={17} aria-hidden="true" /></span>
          <div className="min-w-0">
            <SectionHeading title="Overall customer perception" description="Executive summary" />
            <p className="max-w-4xl whitespace-pre-wrap text-[13px] leading-7 text-body">{report.perception || 'No executive summary is available.'}</p>
          </div>
        </div>
      </Card>
      <div className="grid items-start gap-4 xl:grid-cols-2">
        {SECTIONS.filter(([key]) => Array.isArray(report[key])).map((section) => <ReportSection key={section[0]} section={section} points={report[section[0]]} />)}
      </div>
    </div> : <EmptyState>No overall report is available for this analysis.</EmptyState>}
  </Loadable>
}
