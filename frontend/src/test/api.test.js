import { expect, it, vi } from 'vitest'

const get = vi.fn()
const post = vi.fn()
vi.mock('axios', () => ({ default: { create: vi.fn(() => ({ get, post })) } }))

it('latestRun requests the backend latest-analysis endpoint and returns parsed response data', async () => {
  const { api } = await import('../services/api.js')
  const response = { execution: { state: 'completed' }, completeness_status: 'complete', run: null,
    has_successful_analysis: true, metadata_state: 'available' }
  get.mockResolvedValueOnce({ data: response })
  await expect(api.latestRun(null)).resolves.toEqual(response)
  expect(get).toHaveBeenCalledWith('/latest', { signal: undefined })
})

it('latestRun propagates HTTP request failures', async () => {
  const { api } = await import('../services/api.js')
  const failure = new Error('offline')
  get.mockRejectedValueOnce(failure)
  await expect(api.latestRun(null)).rejects.toBe(failure)
})

it('uses the existing preprocessing inspection and run endpoints', async () => {
  const { api } = await import('../services/api.js')
  const inspection = { total_records: 12, malformed_rows: 0 }
  const signal = new AbortController().signal
  get.mockResolvedValueOnce({ data: inspection })
  post.mockResolvedValueOnce({ data: { state: 'running', stage: 'queued' } })

  await expect(api.preprocessingInspect(null, signal)).resolves.toEqual(inspection)
  expect(get).toHaveBeenCalledWith('/inspect', { signal })
  await expect(api.runPreprocessing()).resolves.toEqual({ state: 'running', stage: 'queued' })
  expect(post).toHaveBeenCalledWith('/run')
})
