import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { SENTIMENTS } from '../utils/sentiment.js'

const tick = { fontSize: 11, fill: 'var(--color-muted)', fontWeight: 500 }
const tooltip = { background: 'var(--color-surface)', border: '1px solid var(--color-line)', borderRadius: 9, color: 'var(--color-ink)', fontSize: 12, boxShadow: '0 8px 24px rgb(22 39 30 / 10%)' }
const itemText = { color: 'var(--color-ink)' }
const legendText = (value) => <span className="text-[11px] font-medium text-body">{value}</span>

export function RatingChart({ data, height = 250 }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, left: -12, right: 8, bottom: 4 }}>
        <CartesianGrid vertical={false} stroke="var(--color-line)" strokeDasharray="3 5" />
        <XAxis dataKey="rating" tickFormatter={(n) => `${n}★`} tick={tick} tickLine={false} axisLine={{ stroke: 'var(--color-line)' }} />
        <YAxis allowDecimals={false} tick={tick} tickLine={false} axisLine={false} />
        <Tooltip cursor={{ fill: 'var(--color-subtle)' }} contentStyle={tooltip} itemStyle={itemText} labelFormatter={(n) => `${n} star`} />
        <Bar dataKey="count" name="Reviews" fill="var(--color-brand)" maxBarSize={42} radius={[5, 5, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function SentimentDonut({ sentiment, compact = false }) {
  const data = SENTIMENTS.map(({ key, label, color }) => ({
    name: label,
    value: Number(sentiment?.[key]?.count ?? 0),
    color,
  })).filter((item) => item.value > 0)
  const total = data.reduce((sum, item) => sum + item.value, 0)
  if (!total) return <p className="py-8 text-center text-[13px] text-muted">No sentiment mentions are available.</p>
  return (
    <div className={`grid items-center gap-3 ${compact ? 'grid-cols-[minmax(120px,160px)_1fr]' : 'sm:grid-cols-[minmax(160px,210px)_1fr]'}`}>
      <div className="relative h-[170px]">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius="68%" outerRadius="88%" paddingAngle={2} stroke="var(--color-surface)" strokeWidth={3} isAnimationActive={false}>
              {data.map((entry) => <Cell key={entry.name} fill={entry.color} />)}
            </Pie>
            <Tooltip contentStyle={tooltip} itemStyle={itemText} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <strong className="text-[25px] font-semibold tracking-tight text-ink">{total.toLocaleString()}</strong>
          <span className="text-[10px] font-medium uppercase tracking-[.1em] text-muted">mentions</span>
        </div>
      </div>
      <ul className="space-y-2.5">
        {SENTIMENTS.map(({ key, label, color }) => {
          const item = data.find((entry) => entry.name === label)
          const value = item?.value ?? 0
          const percent = total ? Math.round((value / total) * 100) : 0
          return <li key={key} className="flex items-center justify-between gap-2 text-[12px]">
            <span className="flex items-center gap-2 text-body"><i aria-hidden="true" className="size-2 rounded-full" style={{ backgroundColor: color }} />{label}</span>
            <span className="tabular-nums text-muted">{value.toLocaleString()} <span className="ml-1 text-[10px]">({percent}%)</span></span>
          </li>
        })}
      </ul>
    </div>
  )
}

export function DimensionSentimentChart({ dimensions, height }) {
  const data = dimensions
    .filter((d) => d.review_count > 0)
    .map((d) => ({ name: d.name, ...d.distribution }))
  if (!data.length) return <p className="text-[13px] text-muted">No dimension mentions were found.</p>
  return (
    <ResponsiveContainer width="100%" height={height ?? Math.max(220, data.length * 38 + 55)}>
      <BarChart data={data} layout="vertical" barSize={17} margin={{ top: 6, right: 12, bottom: 4, left: 0 }}>
        <CartesianGrid horizontal={false} stroke="var(--color-line)" strokeDasharray="3 5" />
        <XAxis type="number" allowDecimals={false} tick={tick} tickLine={false} axisLine={false} />
        <YAxis type="category" dataKey="name" width={184} interval={0} tick={tick} tickLine={false} axisLine={false} />
        <Tooltip cursor={{ fill: 'var(--color-subtle)' }} contentStyle={tooltip} itemStyle={itemText} />
        <Legend formatter={legendText} iconType="circle" iconSize={8} itemSorter={null} />
        {SENTIMENTS.map((s) => (
          <Bar key={s.key} dataKey={s.key} name={s.label} stackId="s" fill={s.color} stroke="var(--color-surface)" strokeWidth={1} isAnimationActive={false} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  )
}

export function ReviewTimelineChart({ data }) {
  const points = Object.entries(data ?? {}).map(([period, count]) => ({ period, count: Number(count) }))
  if (!points.length) return <p className="text-[13px] text-muted">No dated review records are available for a timeline.</p>
  return (
    <ResponsiveContainer width="100%" height={250}>
      <LineChart data={points} margin={{ top: 12, right: 12, bottom: 6, left: -14 }}>
        <CartesianGrid vertical={false} stroke="var(--color-line)" strokeDasharray="3 5" />
        <XAxis dataKey="period" tick={tick} tickLine={false} axisLine={{ stroke: 'var(--color-line)' }} minTickGap={20} />
        <YAxis allowDecimals={false} tick={tick} tickLine={false} axisLine={false} />
        <Tooltip contentStyle={tooltip} itemStyle={itemText} />
        <Line type="monotone" dataKey="count" name="Reviews" stroke="var(--color-brand)" strokeWidth={2.5} dot={{ r: 3, fill: 'var(--color-brand)', strokeWidth: 0 }} activeDot={{ r: 5 }} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  )
}
