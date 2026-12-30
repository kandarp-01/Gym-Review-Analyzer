import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import Analytics from '../pages/Analytics.jsx'
import Preprocessing from '../pages/Preprocessing.jsx'
import Reviews from '../pages/Reviews.jsx'
import { api } from '../services/api.js'

vi.mock('../services/api.js', () => ({
  api: {
    overview: vi.fn(),
    dimensions: vi.fn(),
    preprocessingInspect: vi.fn(),
    preprocessingStatus: vi.fn(),
    preprocessingReport: vi.fn(),
    runPreprocessing: vi.fn(),
    reviews: vi.fn(),
  },
}))

const overview = {
  total_reviews: 5,
  reviews_with_text: 4,
  average_rating: 4.2,
  total_mentions: 8,
  sentiment: {
    positive: { count: 4, percent: 50 },
    neutral: { count: 2, percent: 25 },
    mixed: { count: 1, percent: 12.5 },
    negative: { count: 1, percent: 12.5 },
  },
  rating_distribution: [{ rating: 1, count: 0 }, { rating: 2, count: 0 }, { rating: 3, count: 1 }, { rating: 4, count: 2 }, { rating: 5, count: 2 }],
}

beforeEach(() => {
  vi.clearAllMocks()
  api.overview.mockResolvedValue(overview)
  api.dimensions.mockResolvedValue([])
  api.preprocessingInspect.mockResolvedValue({ review_date_distribution: { '2026-01': 3 } })
})

afterEach(cleanup)

describe('redesigned analysis pages', () => {
  it('builds analytics from real overview and dated source counts', async () => {
    render(<Analytics />)
    expect(await screen.findByText('Dimension mentions')).toBeTruthy()
    expect(screen.getByText('Review volume over time')).toBeTruthy()
    expect(api.preprocessingInspect).toHaveBeenCalled()
  })

  it('shows preprocessing results and starts the existing workflow on request', async () => {
    api.preprocessingStatus.mockResolvedValue({ state: 'completed', stage: null, error: null })
    api.preprocessingReport.mockResolvedValue({
      input_file: 'reviews.csv',
      processed_at: '2026-01-01T00:00:00Z',
      input_record_count: 7,
      valid_record_count: 6,
      duplicate_count: 1,
      rejected_record_count: 0,
      valid_with_text: 5,
      valid_rating_only: 1,
      validation_warnings: {},
      validation_errors: [],
      processing_duration_seconds: 0.4,
    })
    api.preprocessingInspect.mockResolvedValue({
      total_records: 7,
      parsed_records: 7,
      malformed_rows: 0,
      valid_review_count: 6,
      empty_review_text: 1,
      invalid_ratings: 0,
      exact_duplicate_rows: 1,
      total_columns: 4,
      encoding: 'utf-8',
      missing_expected_columns: [],
      unexpected_columns: [],
      rating_distribution: { '1': 0, '2': 0, '3': 1, '4': 2, '5': 3 },
    })
    api.runPreprocessing.mockResolvedValue({ state: 'running', stage: 'queued', error: null })

    render(<Preprocessing />)
    expect(await screen.findByText('Source records')).toBeTruthy()
    expect(screen.getByText('Input records')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Run preprocessing again' }))
    expect(await screen.findByText('The run is queued and waiting to begin.')).toBeTruthy()
    expect(api.runPreprocessing).toHaveBeenCalledTimes(1)
  })

  it('opens complete review details from an explorer result', async () => {
    api.reviews.mockResolvedValue({
      items: [{
        review_id: 'review-1',
        reviewer_name: 'Sample Member',
        reviewer_id: 'member-1',
        gym_name: 'Sample Gym',
        original_review: 'Helpful staff and clean equipment.',
        cleaned_review: 'Helpful staff and clean equipment.',
        has_text: true,
        rating: 5,
        review_date: '2026-01-01',
        owner_response: 'Thank you for sharing.',
        review_likes: 2,
        review_link: null,
        source_row: 3,
        warnings: [],
        dimensions: [{ name: 'Cleanliness and Hygiene', sentiment: 'positive' }],
      }],
      total: 1,
      page: 1,
      page_size: 20,
      total_pages: 1,
    })
    render(<Reviews query="" />)
    fireEvent.click(await screen.findByRole('button', { name: /Helpful staff and clean equipment/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Review details' })
    expect(dialog.textContent).toContain('Sample Gym')
    expect(dialog.textContent).toContain('Thank you for sharing.')
    expect(dialog.textContent).toContain('review-1')
  })
})
