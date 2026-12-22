import { expect, it, vi } from 'vitest'

const get = vi.fn()
vi.mock('axios', () => ({ default: { create: vi.fn(() => ({ get })) } }))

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
