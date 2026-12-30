import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ChatWidget from './ChatWidget.jsx'
import { api } from '../services/api.js'

vi.mock('../services/api.js', () => ({ api: { chatSuggestions: vi.fn(), sendChat: vi.fn(), clearChatSession: vi.fn() } }))

describe('ChatWidget', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.chatSuggestions.mockResolvedValue({ suggestions: ['What are the equipment complaints?'] })
    api.clearChatSession.mockResolvedValue({})
  })

  it('loads suggestions, sends a question, and expands cited review evidence', async () => {
    api.sendChat.mockResolvedValue({ session_id: 'session-one', answer: 'A review mentions a dirty floor.', answer_type: 'REVIEW_BASED', source_type: 'ORIGINAL_REVIEWS', supporting_reviews: [{ review_id: 'r1', review_text: 'The floor was dirty and needed cleaning.', rating: 2, review_date: '2026-05-03', sentiment: 'negative', dimension: 'Cleanliness and Hygiene', review_link: 'https://example.test/r1' }] })
    render(<ChatWidget />)
    fireEvent.click(screen.getByRole('button', { name: 'Ask Gym AI' }))
    fireEvent.click(await screen.findByRole('button', { name: 'What are the equipment complaints?' }))
    expect(await screen.findByText('A review mentions a dirty floor.')).toBeTruthy()
    expect(screen.getByText('Source: Original reviews')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Cleanliness and Hygiene/ }))
    expect(screen.getAllByText('The floor was dirty and needed cleaning.').length).toBe(2)
    fireEvent.click(screen.getByRole('button', { name: 'Open in review explorer' }))
    expect(window.location.hash).toContain('review_id=r1')
  })

  it('keeps session context across turns and clears it', async () => {
    api.sendChat.mockImplementationOnce(({ session_id }) => Promise.resolve({ session_id, answer: 'Cleanliness feedback is mixed.', answer_type: 'ANALYSIS', source_type: 'EXISTING_ANALYSIS' }))
      .mockImplementationOnce(({ session_id }) => Promise.resolve({ session_id, answer: 'Negative feedback mentions dirty floors.', answer_type: 'ANALYSIS', source_type: 'EXISTING_ANALYSIS' }))
    render(<ChatWidget />)
    fireEvent.click(screen.getByRole('button', { name: 'Ask Gym AI' }))
    const input = await screen.findByRole('textbox', { name: 'Ask about gym reviews' })
    fireEvent.change(input, { target: { value: 'How is cleanliness?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send question' }))
    await screen.findByText('Cleanliness feedback is mixed.')
    fireEvent.change(screen.getByRole('textbox', { name: 'Ask about gym reviews' }), { target: { value: 'What about negative feedback?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send question' }))
    await screen.findByText('Negative feedback mentions dirty floors.')
    expect(api.sendChat.mock.calls[0][0].session_id).toBe(api.sendChat.mock.calls[1][0].session_id)
    fireEvent.click(screen.getByRole('button', { name: 'Clear conversation' }))
    expect(api.clearChatSession).toHaveBeenCalledWith(api.sendChat.mock.calls[0][0].session_id)
  })

  it('shows API failures and retries the question', async () => {
    api.sendChat.mockRejectedValueOnce({ response: { data: { detail: 'Ollama is unavailable' } } })
      .mockResolvedValueOnce({ session_id: 'session-two', answer: 'The analysis reports mixed feedback.', answer_type: 'ANALYSIS', source_type: 'EXISTING_ANALYSIS' })
    render(<ChatWidget />)
    fireEvent.click(screen.getByRole('button', { name: 'Ask Gym AI' }))
    fireEvent.change(await screen.findByRole('textbox', { name: 'Ask about gym reviews' }), { target: { value: 'How is equipment?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send question' }))
    expect(await screen.findByText('Ollama is unavailable')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('The analysis reports mixed feedback.')).toBeTruthy()
    expect(api.sendChat).toHaveBeenCalledTimes(2)
  })
})
