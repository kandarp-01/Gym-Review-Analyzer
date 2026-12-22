export const SENTIMENTS = [
  { key: 'positive', label: 'Positive', color: '#399879', chip: 'bg-ok-soft text-ok' },
  { key: 'neutral', label: 'Neutral', color: '#608bb7', chip: 'bg-info-soft text-info' },
  { key: 'mixed', label: 'Mixed', color: '#d69a44', chip: 'bg-warn-soft text-warn' },
  { key: 'negative', label: 'Negative', color: '#d77870', chip: 'bg-bad-soft text-bad' },
]

export const sentimentOf = (key) => SENTIMENTS.find((s) => s.key === key)

export const reviewsHref = (ids) =>
  '#/reviews?' + new URLSearchParams(ids.map((id) => ['review_id', id]))
