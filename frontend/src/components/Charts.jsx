import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { SENTIMENTS } from '../utils/sentiment.js'

const tick = { fontSize: 11, fill: 'var(--color-muted)', fontWeight: 500 }
const tooltip = { background: 'var(--color-surface)', border: '1px solid var(--color-line)', borderRadius: 8, color: 'var(--color-ink)', fontSize: 12 }
const itemText = { color: 'var(--color-ink)' }
const legendText = (value) => <span className="text-xs font-medium text-body">{value}</span>

export function RatingChart({ data }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} margin={{ top: 8, left: -12, right: 8, bottom: 4 }}>
        <CartesianGrid vertical={false} stroke="var(--color-line)" strokeDasharray="3 5" />
        <XAxis dataKey="rating" tickFormatter={(n) => `${n}★`} tick={tick} tickLine={false} axisLine={{ stroke: 'var(--color-line)' }} />
        <YAxis allowDecimals={false} tick={tick} tickLine={false} axisLine={false} />
        <Tooltip cursor={{ fill: 'var(--color-subtle)' }} contentStyle={tooltip} itemStyle={itemText} labelFormatter={(n) => `${n} star`} />
        <Bar dataKey="count" name="Reviews" fill="var(--color-brand)" maxBarSize={44} radius={[5, 5, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function DimensionSentimentChart({ dimensions }) {
  const data = dimensions
    .filter((d) => d.review_count > 0)
    .map((d) => ({ name: d.name, ...d.distribution }))
  if (!data.length) return <p className="text-[13px] text-muted">No dimension mentions were found.</p>
  return (
    <ResponsiveContainer width="100%" height={data.length * 40 + 70}>
      <BarChart data={data} layout="vertical" barSize={18} margin={{ top: 6, right: 12, bottom: 4, left: 0 }}>
        <CartesianGrid horizontal={false} stroke="var(--color-line)" strokeDasharray="3 5" />
        <XAxis type="number" allowDecimals={false} tick={tick} tickLine={false} axisLine={false} />
        <YAxis type="category" dataKey="name" width="auto" interval={0} tick={tick} tickLine={false} axisLine={false} />
        <Tooltip cursor={{ fill: 'var(--color-subtle)' }} contentStyle={tooltip} itemStyle={itemText} />
        <Legend formatter={legendText} iconType="circle" iconSize={8} itemSorter={null} />
        {SENTIMENTS.map((s) => (
          <Bar key={s.key} dataKey={s.key} name={s.label} stackId="s" fill={s.color} stroke="var(--color-surface)" strokeWidth={1} isAnimationActive={false} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  )
}
