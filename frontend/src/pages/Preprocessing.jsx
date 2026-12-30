import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, Check, Circle, Database, Play, RotateCw, ShieldCheck } from 'lucide-react'
import { Card, EmptyState, Loadable, Notice, PageHeading, SectionHeading, StatCard } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { api } from '../services/api.js'

const STAGES = ['loading', 'inspecting', 'normalizing', 'validating', 'deduplicating', 'writing']
const STAGE_LABELS = {
  loading: 'Load source',
  inspecting: 'Inspect fields',
  normalizing: 'Normalize',
  validating: 'Validate',
  deduplicating: 'Deduplicate',
  writing: 'Write outputs',
}

function StageList({ status }) {
  const activeIndex = STAGES.indexOf(status?.stage)
  return <ol className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
    {STAGES.map((stage, index) => {
      const done = status?.state === 'completed' || (status?.state === 'running' && activeIndex >= 0 && index < activeIndex)
      const active = status?.state === 'running' && activeIndex === index
      return <li key={stage} className={`flex min-h-12 items-center gap-3 rounded-lg border px-3 ${done ? 'border-ok/20 bg-ok-soft/50' : active ? 'border-brand/25 bg-brand-soft/50' : 'border-line bg-surface'}`}>
        <span className={`grid size-6 shrink-0 place-items-center rounded-full ${done ? 'bg-ok text-white' : active ? 'bg-brand text-white' : 'bg-subtle text-muted'}`}>
          {done ? <Check size={13} /> : <Circle size={7} fill="currentColor" />}
        </span>
        <span className={`text-[11px] font-medium ${done || active ? 'text-ink' : 'text-muted'}`}>{STAGE_LABELS[stage]}</span>
        {active && <span className="ml-auto size-1.5 animate-pulse rounded-full bg-brand" aria-label="In progress" />}
      </li>
    })}
  </ol>
}

function Metric({ label, value }) {
  return <div className="rounded-lg border border-line bg-surface p-3">
    <dt className="text-[9px] font-semibold uppercase tracking-[.1em] text-muted">{label}</dt>
    <dd className="mt-1.5 text-[16px] font-semibold tabular-nums text-ink">{value ?? '—'}</dd>
  </div>
}

export default function Preprocessing() {
  const inspection = useApi(api.preprocessingInspect)
  const report = useApi(api.preprocessingReport)
  const [status, setStatus] = useState(null)
  const [statusError, setStatusError] = useState('')
  const [runError, setRunError] = useState('')
  const [starting, setStarting] = useState(false)
  const wasRunning = useRef(false)

  const refreshStatus = useCallback(async () => {
    try {
      const result = await api.preprocessingStatus()
      setStatus(result)
      setStatusError('')
      return result
    } catch (error) {
      const detail = error.response?.data?.detail
      setStatusError(typeof detail === 'string' ? detail : 'Could not load preprocessing status.')
      throw error
    }
  }, [])

  useEffect(() => { refreshStatus().catch(() => {}) }, [refreshStatus])
  useEffect(() => {
    if (status?.state !== 'running') return undefined
    const timer = setTimeout(() => {
      refreshStatus().catch(() => { setStatus((current) => current ? { ...current } : current) })
    }, 1400)
    return () => clearTimeout(timer)
  }, [status, statusError, refreshStatus])
  useEffect(() => {
    if (status?.state === 'running') wasRunning.current = true
    if (wasRunning.current && (status?.state === 'completed' || status?.state === 'failed')) {
      wasRunning.current = false
      inspection.refresh()
      report.refresh()
    }
  }, [status?.state])

  async function startRun() {
    setRunError('')
    setStarting(true)
    try {
      const result = await api.runPreprocessing()
      setStatus(result)
      wasRunning.current = result.state === 'running'
    } catch (error) {
      const detail = error.response?.data?.detail
      setRunError(typeof detail === 'string' ? detail : 'Could not start preprocessing.')
    } finally {
      setStarting(false)
    }
  }

  const busy = starting || status?.state === 'running'
  const inspectionData = inspection.data
  const reportData = report.data
  const warningCount = Object.values(reportData?.validation_warnings ?? {}).reduce((sum, value) => sum + Number(value), 0)
  const latestState = status?.state === 'running' ? `Running · ${status.stage ?? 'queued'}` : status?.state === 'completed' ? 'Completed' : status?.state === 'failed' ? 'Failed' : 'Idle'

  return <div className="space-y-6">
    <PageHeading eyebrow="Dataset workflow" title="Preprocessing" description="Inspect source quality and monitor the existing normalization and validation workflow." action={
      <button type="button" onClick={startRun} disabled={busy} className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-brand px-3.5 text-[11px] font-semibold text-white transition hover:bg-brand-strong disabled:cursor-not-allowed disabled:opacity-50">
        {busy ? <RotateCw size={14} className="animate-spin" /> : <Play size={14} />}
        {busy ? 'Preprocessing…' : reportData ? 'Run preprocessing again' : 'Start preprocessing'}
      </button>
    } />
    {statusError && <Notice tone="error" role="alert">{statusError}</Notice>}
    {runError && <Notice tone="error" role="alert">{runError}</Notice>}
    {status?.error && <Notice tone="error" role="alert">{status.error}</Notice>}

    <Card>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <SectionHeading title="Processing workflow" description="Stages and state reported by the preprocessing service." />
        <span className={`rounded-md px-2.5 py-1 text-[10px] font-semibold ${status?.state === 'completed' ? 'bg-ok-soft text-ok' : status?.state === 'failed' ? 'bg-bad-soft text-bad' : status?.state === 'running' ? 'bg-brand-soft text-brand' : 'bg-subtle text-muted'}`}>{latestState}</span>
      </div>
      {status?.stage === 'queued' && <p className="mb-3 text-[11px] text-muted">The run is queued and waiting to begin.</p>}
      {!status && !statusError ? <div role="status" className="h-20 animate-pulse rounded-lg bg-subtle" /> : <StageList status={status} />}
      {status?.state === 'idle' && <p className="mt-3 text-[10px] text-muted">No preprocessing run is active. The saved report below reflects the latest completed dataset preparation.</p>}
    </Card>

    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.1fr)_minmax(320px,.9fr)]">
      <Card>
        <SectionHeading title="Source data inspection" description="Read-only inspection of the currently configured input dataset." />
        <Loadable state={inspection}>{(data) => <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Metric label="Source records" value={data.total_records} />
            <Metric label="Parsed records" value={data.parsed_records} />
            <Metric label="Malformed rows" value={data.malformed_rows} />
            <Metric label="Valid reviews" value={data.valid_review_count} />
            <Metric label="Empty text" value={data.empty_review_text} />
            <Metric label="Invalid ratings" value={data.invalid_ratings} />
            <Metric label="Exact duplicates" value={data.exact_duplicate_rows} />
            <Metric label="Columns" value={data.total_columns} />
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <div className="rounded-lg border border-line p-3">
              <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[.1em] text-muted">Schema check</h3>
              <p className="text-[11px] text-body">Encoding: <strong className="font-semibold text-ink">{data.encoding || 'Not reported'}</strong></p>
              {data.missing_expected_columns?.length > 0 && <p className="mt-2 text-[10px] leading-5 text-bad">Missing expected: {data.missing_expected_columns.join(', ')}</p>}
              {data.unexpected_columns?.length > 0 && <p className="mt-2 text-[10px] leading-5 text-muted">Additional columns: {data.unexpected_columns.join(', ')}</p>}
              {!data.missing_expected_columns?.length && <p className="mt-2 flex items-center gap-1.5 text-[10px] text-ok"><ShieldCheck size={13} />No expected columns are missing</p>}
            </div>
            <div className="rounded-lg border border-line p-3">
              <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[.1em] text-muted">Rating distribution</h3>
              <div className="flex items-end gap-2">
                {Object.entries(data.rating_distribution ?? {}).map(([rating, count]) => {
                  const max = Math.max(1, ...Object.values(data.rating_distribution ?? {}).map(Number))
                  return <div key={rating} className="flex min-w-0 flex-1 flex-col items-center gap-1">
                    <span className="text-[9px] tabular-nums text-muted">{count}</span>
                    <span className="w-full rounded-t bg-brand/75" style={{ height: `${Math.max(4, (Number(count) / max) * 50)}px` }} />
                    <span className="text-[9px] text-muted">{rating}★</span>
                  </div>
                })}
              </div>
            </div>
          </div>
        </>}</Loadable>
      </Card>

      <Card>
        <SectionHeading title="Latest preprocessing report" description="Persisted quality and cleaning results from the service." />
        {report.error ? <Notice tone="info">No saved preprocessing report is available: {report.error}</Notice>
          : reportData ? <>
            <div className="grid grid-cols-2 gap-2">
              <Metric label="Input records" value={reportData.input_record_count} />
              <Metric label="Valid records" value={reportData.valid_record_count} />
              <Metric label="Duplicates removed" value={reportData.duplicate_count} />
              <Metric label="Rejected records" value={reportData.rejected_record_count} />
              <Metric label="With written text" value={reportData.valid_with_text} />
              <Metric label="Rating only" value={reportData.valid_rating_only} />
              <Metric label="Warnings" value={warningCount} />
              <Metric label="Duration" value={reportData.processing_duration_seconds === undefined ? '—' : `${reportData.processing_duration_seconds}s`} />
            </div>
            <p className="mt-3 text-[10px] text-muted">{reportData.input_file}{reportData.processed_at ? ` · ${new Date(reportData.processed_at).toLocaleString()}` : ''}</p>
            {reportData.validation_errors?.length > 0 && <div className="mt-4 rounded-lg border border-warn/20 bg-warn-soft/50 p-3">
              <h3 className="flex items-center gap-1.5 text-[10px] font-semibold text-warn"><AlertTriangle size={13} />Validation issues ({reportData.validation_errors.length})</h3>
              <ul className="mt-2 space-y-1 text-[10px] text-body">{reportData.validation_errors.slice(0, 5).map((item, index) => <li key={`${item.source_row}-${index}`}>Source row {item.source_row}: {item.reason}</li>)}</ul>
            </div>}
          </> : <EmptyState>Loading saved report…</EmptyState>}
      </Card>
    </div>
  </div>
}
