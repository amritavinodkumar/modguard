import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { SENTIMENT_COLORS, SERIES, titleCase } from '../lib/format'

const AXIS = { stroke: '#2e3d60', tick: { fill: '#7584a0', fontSize: 11 }, tickLine: false, axisLine: false }
const GRID = <CartesianGrid stroke="#1d2842" vertical={false} />

export function ChartTip({ active, payload, label, labelFormatter }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-ink-500 bg-ink-850 px-3 py-2 text-xs shadow-xl">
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
  const total = data.reduce((s, d) => s + d.value, 0)
  return (
    <div className="flex flex-wrap items-center justify-center gap-5">
      <div style={{ width: height, height }} className="shrink-0">
        <ResponsiveContainer>
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="90%" paddingAngle={2} stroke="#111a2e" strokeWidth={2} isAnimationActive={false}>
              {data.map((d) => <Cell key={d.name} fill={SENTIMENT_COLORS[d.name]} />)}
            </Pie>
            <Tooltip content={<ChartTip />} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="min-w-[150px] flex-1 space-y-3">
        {data.map((d) => (
          <li key={d.name} className="flex items-center gap-3 text-sm">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: SENTIMENT_COLORS[d.name] }} />
            <span className="text-mist-300">{titleCase(d.name)}</span>
            <span className="ml-auto tabular-nums text-mist-100">{d.value}</span>
            <span className="w-9 text-right text-xs tabular-nums text-mist-500">{total ? Math.round((100 * d.value) / total) : 0}%</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function HBar({ data, dataKey = 'value', nameKey = 'name', height = 260, color = SERIES[0], nameFormatter = titleCase }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 16 }} barCategoryGap={6}>
        <CartesianGrid stroke="#1d2842" horizontal={false} />
        <XAxis type="number" {...AXIS} allowDecimals={false} />
        <YAxis type="category" dataKey={nameKey} {...AXIS} width={130} tickFormatter={nameFormatter} />
        <Tooltip content={<ChartTip labelFormatter={nameFormatter} />} cursor={{ fill: 'rgba(255,255,255,0.03)' }} />
        <Bar dataKey={dataKey} name="Comments" fill={color} radius={[0, 4, 4, 0]} maxBarSize={18} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function GroupedBar({ data, keys, xKey, height = 280, colors = SERIES, xFormatter }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ left: -12, right: 8 }} barGap={2}>
        {GRID}
        <XAxis dataKey={xKey} {...AXIS} tickFormatter={xFormatter} interval={0} />
        <YAxis {...AXIS} allowDecimals={false} />
        <Tooltip content={<ChartTip />} cursor={{ fill: 'rgba(255,255,255,0.03)' }} />
        <Legend formatter={legendFmt} iconType="square" iconSize={9} />
        {keys.map((k, i) => <Bar key={k} dataKey={k} fill={colors[i]} radius={[4, 4, 0, 0]} maxBarSize={22} isAnimationActive={false} />)}
      </BarChart>
    </ResponsiveContainer>
  )
}

export function TrendLines({ data, keys, xKey = 'date', height = 280, colors = SERIES, xFormatter }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ left: -12, right: 12 }}>
        {GRID}
        <XAxis dataKey={xKey} {...AXIS} tickFormatter={xFormatter} />
        <YAxis {...AXIS} allowDecimals={false} />
        <Tooltip content={<ChartTip labelFormatter={xFormatter} />} cursor={{ stroke: '#2e3d60' }} />
        <Legend formatter={legendFmt} iconType="plainline" iconSize={14} />
        {keys.map((k, i) => <Line key={k} type="linear" dataKey={k} stroke={colors[i]} strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: '#111a2e' }} isAnimationActive={false} />)}
      </LineChart>
    </ResponsiveContainer>
  )
}
