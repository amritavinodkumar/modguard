import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { SENTIMENT_COLORS, SERIES, titleCase } from '../lib/format'

import { useChartInk } from '../context/ThemeContext'

// Axis, grid and hover colours follow the light/dark theme
function useInk() {
  const ink = useChartInk()
  return { ink, AXIS: { stroke: ink.grid, tick: { fill: ink.tick, fontSize: 11 }, tickLine: false, axisLine: false },
    CURSOR: { fill: ink.cursor } }
}

export function ChartTip({ active, payload, label, labelFormatter }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-xl border border-white/10 bg-ink-850/95 px-3 py-2 text-xs shadow-2xl backdrop-blur">
      {label != null && <p className="mb-1 font-medium text-mist-100">{labelFormatter ? labelFormatter(label) : label}</p>}
      {payload.map((p) => (
        <p key={p.dataKey || p.name} className="flex items-center gap-2 text-mist-300">
          <span className="h-2 w-2 rounded-sm" style={{ background: p.color || p.payload?.fill }} />
          {titleCase(p.name)}: <span className="ml-auto font-medium tabular-nums text-mist-100">{p.value}</span>
        </p>
      ))}
    </div>
  )
}

const legendFmt = (v) => <span className="text-xs text-mist-300">{titleCase(v)}</span>

export function SentimentDonut({ data, height = 150 }) {
  const { ink, AXIS, CURSOR } = useInk()
  const total = data.reduce((s, d) => s + d.value, 0)
  return (
    <div className="flex flex-wrap items-center justify-center gap-5">
      <div style={{ width: height, height }} className="shrink-0">
        <ResponsiveContainer>
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="90%" paddingAngle={2} stroke={ink.surface} strokeWidth={3} cornerRadius={4} animationDuration={900}>
              {data.map((d) => <Cell key={d.name} fill={SENTIMENT_COLORS[d.name]} />)}
            </Pie>
            <Tooltip content={<ChartTip />} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="min-w-[150px] flex-1 space-y-3">
        {data.map((d) => (
          <li key={d.name} className="flex items-center gap-3 text-sm">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: SENTIMENT_COLORS[d.name] }} />
            <span className="text-mist-300">{titleCase(d.name)}</span>
            <span className="ml-auto tabular-nums text-mist-100">{d.value}</span>
            <span className="w-9 text-right text-xs tabular-nums text-mist-500">{total ? Math.round((100 * d.value) / total) : 0}%</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function HBar({ data, dataKey = 'value', nameKey = 'name', height = 260, color = '#8a73ec', nameFormatter = titleCase }) {
  const { ink, AXIS, CURSOR } = useInk()
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16 }} barCategoryGap={6}>
        <CartesianGrid stroke={ink.grid} horizontal={false} />
        <XAxis type="number" {...AXIS} allowDecimals={false} />
        <YAxis type="category" dataKey={nameKey} {...AXIS} width={130} tickFormatter={nameFormatter} />
        <Tooltip content={<ChartTip labelFormatter={nameFormatter} />} cursor={CURSOR} />
        <Bar dataKey={dataKey} name="Comments" fill={color} radius={[0, 6, 6, 0]} maxBarSize={18} animationDuration={800} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function GroupedBar({ data, keys, xKey, height = 280, colors = SERIES, xFormatter }) {
  const { ink, AXIS, CURSOR } = useInk()
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ left: -12, right: 8 }} barGap={2}>
        <CartesianGrid stroke={ink.grid} vertical={false} />
        <XAxis dataKey={xKey} {...AXIS} tickFormatter={xFormatter} interval={0} />
        <YAxis {...AXIS} allowDecimals={false} />
        <Tooltip content={<ChartTip />} cursor={CURSOR} />
        <Legend formatter={legendFmt} iconType="circle" iconSize={8} />
        {keys.map((k, i) => <Bar key={k} dataKey={k} fill={colors[i]} radius={[6, 6, 0, 0]} maxBarSize={22} animationDuration={800} />)}
      </BarChart>
    </ResponsiveContainer>
  )
}

export function TrendLines({ data, keys, xKey = 'date', height = 280, colors = SERIES, xFormatter }) {
  const { ink, AXIS, CURSOR } = useInk()
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ left: -12, right: 12 }}>
        <CartesianGrid stroke={ink.grid} vertical={false} />
        <XAxis dataKey={xKey} {...AXIS} tickFormatter={xFormatter} />
        <YAxis {...AXIS} allowDecimals={false} />
        <Tooltip content={<ChartTip labelFormatter={xFormatter} />} cursor={{ stroke: 'rgba(196,181,253,0.35)' }} />
        <Legend formatter={legendFmt} iconType="plainline" iconSize={14} />
        {keys.map((k, i) => <Line key={k} type="linear" dataKey={k} stroke={colors[i]} strokeWidth={2} dot={false} activeDot={{ r: 5, strokeWidth: 2, stroke: ink.surface }} animationDuration={900} />)}
      </LineChart>
    </ResponsiveContainer>
  )
}
