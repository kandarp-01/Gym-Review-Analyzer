import { useApi } from '../hooks/useApi.js'
import { api } from '../services/api.js'
import { Card, Loadable, Notice, PageHeading, SectionHeading, StatCard } from '../components/ui.jsx'
import { DimensionSentimentChart, RatingChart, ReviewTimelineChart, SentimentDonut } from '../components/Charts.jsx'
import { Activity, MessageSquareText, Star } from 'lucide-react'

export default function Analytics() {
  const overview = useApi(api.overview)
  const dimensions = useApi(api.dimensions)
  const inspection = useApi(api.preprocessingInspect)

  return <div className="space-y-6">
    <PageHeading eyebrow="Patterns and distributions" title="Analytics" description="Explore sentiment, ratings, and dated review volume from the available dataset." />
    <Loadable state={overview}>{(data) => <>
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard label="Analyzed reviews" value={data.total_reviews.toLocaleString()} note={`${data.reviews_with_text.toLocaleString()} with text`} Icon={MessageSquareText} tone="info" />
        <StatCard label="Average rating" value={data.average_rating === null ? '—' : Number(data.average_rating).toFixed(2)} note="out of 5 stars" Icon={Star} tone="warm" />
        <StatCard label="Dimension mentions" value={data.total_mentions.toLocaleString()} note="sentiment-classified mentions" Icon={Activity} tone="brand" />
      </div>
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Card><SectionHeading title="Sentiment distribution" description="Share and count across analyzed dimension mentions." /><SentimentDonut sentiment={data.sentiment} /></Card>
        <Card><SectionHeading title="Review ratings" description="Rating counts from analyzed reviews." /><RatingChart data={data.rating_distribution} /></Card>
      </div>
      <Card><SectionHeading title="Sentiment by dimension" description="Positive, neutral, mixed, and negative mention counts." /><Loadable state={dimensions}>{(items) => <DimensionSentimentChart dimensions={items} />}</Loadable></Card>
      <Card>
        <SectionHeading title="Review volume over time" description="Monthly counts from the source dataset; shown only where review dates are available." />
        {inspection.error
          ? <Notice tone="info">Dated review volume is unavailable because the source dataset could not be inspected: {inspection.error}</Notice>
          : inspection.data === null
            ? <div role="status" className="h-[250px] animate-pulse rounded-lg bg-subtle" />
            : <ReviewTimelineChart data={inspection.data.review_date_distribution} />}
      </Card>
    </>}</Loadable>
  </div>
}
