import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, act, cleanup, fireEvent } from '@testing-library/react'
import { useLatestRun } from '../hooks/useApi.js'
import { api } from '../services/api.js'
import Dashboard from '../pages/Dashboard.jsx'
import Report from '../pages/Report.jsx'
import { ReviewImages } from '../components/ui.jsx'
import App from '../App.jsx'

vi.mock('../services/api.js', () => ({ api: { latestRun: vi.fn(), overview: vi.fn(), dimensions: vi.fn(), report: vi.fn() } }))
const complete = { execution: { state: 'completed' }, completeness_status: 'complete', run: { completeness: { status: 'complete' } }, has_successful_analysis: true }
const partial = { ...complete, completeness_status: 'partial', run: { completeness: { status: 'partial' }, failure_counts: { classification: 1 }, failed_summary_names: ['Equipment'] } }
const failed = { execution: { state: 'failed' }, completeness_status: 'failed', run: { completeness: { status: 'failed' }, failure_counts: { classification: 2 } }, has_successful_analysis: true }
const noData = { ...failed, has_successful_analysis: false }
const overview = { stale: false, failed_reviews: 0, failed_summaries: [], total_reviews: 2, reviews_with_text: 2, average_rating: 4, sentiment: { positive: { percent: 50, count: 1 }, negative: { percent: 0, count: 0 } }, total_mentions: 2, most_appreciated: [], most_criticized: [], rating_distribution: [], generated_at: new Date().toISOString(), model: 'test' }
const report = { perception: 'Good', strengths: [{ text: 'Helpful staff', review_ids: ['r1'] }], weaknesses: [], frequent_complaints: [], improvement_areas: [], satisfaction_patterns: [], recommendations: [] }

function Probe() { const latest = useLatestRun(); return <div>{latest.data?.execution.state ?? 'loading'}</div> }
beforeEach(() => { vi.useFakeTimers(); api.latestRun.mockReset(); api.overview.mockResolvedValue(overview); api.dimensions.mockResolvedValue([]); api.report.mockResolvedValue({ report }) })
afterEach(() => { cleanup(); localStorage.removeItem('gym-review-theme'); delete document.documentElement.dataset.theme; vi.useRealTimers() })

it('renders infrastructure smoke test in jsdom', () => { render(<p>Vitest DOM ready</p>); expect(screen.getByText('Vitest DOM ready')).toBeTruthy() })
it('Dashboard complete run shows data without incomplete warning', async () => { api.latestRun.mockResolvedValue(complete); render(<Dashboard />); await act(async () => {}); expect(screen.getByText(/Total reviews/)).toBeTruthy(); expect(screen.queryByText(/partial analysis/i)).toBeNull() })
it('Dashboard partial run shows warning', async () => { api.latestRun.mockResolvedValue(partial); render(<Dashboard />); await act(async () => {}); expect(screen.getByText(/partial analysis/i)).toBeTruthy() })
it('Dashboard failed run labels previous successful data', async () => { api.latestRun.mockResolvedValue(failed); render(<Dashboard />); await act(async () => {}); expect(screen.getByText(/last successful analysis/i)).toBeTruthy() })
it('Dashboard first failure does not render successful data', async () => { api.latestRun.mockResolvedValue(noData); api.overview.mockRejectedValue({ response: { data: { detail: 'No analysis results yet' } } }); render(<Dashboard />); await act(async () => {}); expect(screen.getByRole('alert').textContent).toMatch(/No analysis results yet/) })
it('Report preserves and labels prior successful report on failure', async () => { api.latestRun.mockResolvedValue(failed); render(<Report />); await act(async () => {}); expect(screen.getByText('Helpful staff')).toBeTruthy(); expect(screen.getByText(/last successfully generated report/i)).toBeTruthy() })
it('Report shows partial warning', async () => { api.latestRun.mockResolvedValue(partial); render(<Report />); await act(async () => {}); expect(screen.getByText(/partial results/i)).toBeTruthy() })
it('Report first failure has no fake report', async () => { api.latestRun.mockResolvedValue(noData); api.report.mockRejectedValue({ response: { data: { detail: 'No analysis results yet' } } }); render(<Report />); await act(async () => {}); expect(screen.getByRole('alert')).toBeTruthy() })
it('polls every two seconds while running and stops at terminal state', async () => { api.latestRun.mockResolvedValueOnce({ ...complete, execution: { state: 'running' } }).mockResolvedValueOnce(complete); render(<Probe />); await act(async () => {}); expect(api.latestRun).toHaveBeenCalledTimes(1); await act(async () => { await vi.advanceTimersByTimeAsync(2000) }); expect(api.latestRun).toHaveBeenCalledTimes(2); await act(async () => { await vi.advanceTimersByTimeAsync(6000) }); expect(api.latestRun).toHaveBeenCalledTimes(2) })
it('cleans polling timer on unmount', async () => { api.latestRun.mockResolvedValue({ ...complete, execution: { state: 'running' } }); const view = render(<Probe />); await act(async () => {}); view.unmount(); await act(async () => { await vi.advanceTimersByTimeAsync(4000) }); expect(api.latestRun).toHaveBeenCalledTimes(1) })
it.each(['completed', 'failed'])('Dashboard refreshes overview and dimensions after running to %s', async (terminal) => {
  api.latestRun.mockResolvedValueOnce({ ...complete, execution: { state: 'running' } }).mockResolvedValueOnce({ ...complete, execution: { state: terminal } })
  render(<Dashboard />); await act(async () => {}); const before = [api.overview.mock.calls.length, api.dimensions.mock.calls.length]
  await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
  expect(api.overview.mock.calls.length).toBeGreaterThan(before[0]); expect(api.dimensions.mock.calls.length).toBeGreaterThan(before[1])
})
it('Report refreshes report data after terminal transition', async () => {
  api.latestRun.mockResolvedValueOnce({ ...complete, execution: { state: 'running' } }).mockResolvedValueOnce(complete)
  render(<Report />); await act(async () => {}); const before = api.report.mock.calls.length
  await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
  expect(api.report.mock.calls.length).toBeGreaterThan(before)
})
it('does not start another poll while the prior latest request is pending', async () => {
  let resolve
  api.latestRun.mockResolvedValueOnce({ ...complete, execution: { state: 'running' } })
    .mockImplementationOnce(() => new Promise((r) => { resolve = r }))
  render(<Probe />); await act(async () => {}); await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
  expect(api.latestRun).toHaveBeenCalledTimes(2)
  await act(async () => { await vi.advanceTimersByTimeAsync(6000) })
  expect(api.latestRun).toHaveBeenCalledTimes(2)
  await act(async () => resolve(complete))
})
it('retries a failed running poll and recovers when a later poll succeeds', async () => {
  api.latestRun.mockResolvedValueOnce({ ...complete, execution: { state: 'running' } })
    .mockRejectedValueOnce(new Error('temporary')).mockResolvedValueOnce(complete)
  render(<Probe />); await act(async () => {}); await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
  expect(api.latestRun).toHaveBeenCalledTimes(2)
  await act(async () => { await vi.advanceTimersByTimeAsync(2000) })
  expect(api.latestRun).toHaveBeenCalledTimes(3); expect(screen.getByText('completed')).toBeTruthy()
})

it('renders no gallery for a review without image URLs', () => {
  const { container } = render(<ReviewImages review={{ review_img_urls: '', review_img_url: null }} />)
  expect(container.firstChild).toBeNull()
})

it('opens and navigates a multi-image lightbox, then closes with Escape', async () => {
  render(<ReviewImages review={{ reviewer_name: 'Reviewer', review_img_urls: ['https://images.test/a.jpg', 'https://images.test/b.jpg'] }} />)
  await act(async () => { screen.getByRole('button', { name: 'Preview review image 1 of 2' }).click() })
  expect(screen.getByRole('dialog', { name: 'Review image preview' })).toBeTruthy()
  expect(document.body.style.overflow).toBe('hidden')
  await act(async () => { screen.getByRole('button', { name: 'Next image' }).click() })
  expect(screen.getByRole('dialog').querySelector('img').getAttribute('src')).toBe('https://images.test/b.jpg')
  await act(async () => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })) })
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(document.body.style.overflow).toBe('')
})

it('shows a fallback when an attached image fails to load', async () => {
  render(<ReviewImages review={{ review_img_url: 'https://images.test/broken.jpg' }} />)
  await act(async () => { screen.getByRole('img').dispatchEvent(new Event('error')) })
  expect(screen.getByText('Image unavailable')).toBeTruthy()
})

it('toggles the theme instantly and persists the selected theme', async () => {
  localStorage.removeItem('gym-review-theme')
  api.latestRun.mockResolvedValue(complete)
  render(<App />)
  expect(document.documentElement.dataset.theme).toBe('light')
  fireEvent.click(screen.getByRole('button', { name: 'Switch to dark theme' }))
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(localStorage.getItem('gym-review-theme')).toBe('dark')
})

it('uses the operating system theme when no preference has been saved', () => {
  localStorage.removeItem('gym-review-theme')
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  api.latestRun.mockResolvedValue(complete)
  render(<App />)
  expect(document.documentElement.dataset.theme).toBe('dark')
  vi.unstubAllGlobals()
})
