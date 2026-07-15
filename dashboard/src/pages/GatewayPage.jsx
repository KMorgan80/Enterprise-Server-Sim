import { useState } from 'react'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ResponsiveContainer,
} from 'recharts'
import { usePolling } from '../hooks/usePolling'

const COLORS = [
  '#60a5fa','#34d399','#fbbf24','#f87171',
  '#a78bfa','#fb923c','#38bdf8','#4ade80',
]

const MINUTES_OPTIONS = [15, 30, 60, 120]

function pivotByTime(rows, valueKey) {
  const map = new Map()
  const servers = [...new Set(rows.map(r => r.server))]
  rows.forEach(r => {
    const t = new Date(r.time).toLocaleTimeString()
    if (!map.has(t)) map.set(t, { time: t })
    map.get(t)[r.server] = r[valueKey]
  })
  return { points: [...map.values()], servers }
}

function MetricChart({ title, rows, valueKey, unit, yDomain }) {
  if (!rows?.length) return (
    <div className="bg-gray-800 rounded-xl border border-gray-700 p-5">
      <p className="text-gray-400 text-sm">{title} — no data</p>
    </div>
  )
  const { points, servers } = pivotByTime(rows, valueKey)
  return (
    <div className="bg-gray-800 rounded-xl border border-gray-700 p-5">
      <h2 className="font-semibold text-gray-200 mb-4">{title}</h2>
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={points} margin={{ top: 4, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
          <XAxis dataKey="time" tick={{ fill: '#6b7280', fontSize: 11 }} interval="preserveStartEnd" />
          <YAxis domain={yDomain} tick={{ fill: '#6b7280', fontSize: 11 }} unit={unit} width={50} />
          <Tooltip contentStyle={{ background: '#1f2937', border: '1px solid #374151', color: '#f3f4f6' }} />
          <Legend wrapperStyle={{ color: '#9ca3af', fontSize: 12 }} />
          {servers.map((s, i) => (
            <Line key={s} type="monotone" dataKey={s} stroke={COLORS[i % COLORS.length]}
              dot={false} strokeWidth={2} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export default function GatewayPage() {
  const [minutes, setMinutes] = useState(30)
  const { data: history  } = usePolling(`/api/gateway/history?minutes=${minutes}`, 10_000)
  const { data: current  } = usePolling('/api/gateway/current', 5_000)

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-white">Gateway Metrics</h1>
        <div className="flex gap-2">
          {MINUTES_OPTIONS.map(m => (
            <button
              key={m}
              onClick={() => setMinutes(m)}
              className={`px-3 py-1.5 rounded text-sm transition-colors ${minutes === m ? 'bg-blue-600 text-white' : 'bg-gray-700 text-gray-400 hover:bg-gray-600'}`}
            >
              {m}m
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <MetricChart title="Requests / sec"  rows={history} valueKey="requests_per_sec" unit=" rps" />
        <MetricChart title="Error Rate"      rows={history} valueKey="error_rate"        unit="%"    yDomain={[0, 40]} />
        <MetricChart title="Latency"         rows={history} valueKey="latency_ms"        unit=" ms"  />
      </div>

      {/* Current readings table */}
      <div className="bg-gray-800 rounded-xl border border-gray-700">
        <div className="px-5 py-4 border-b border-gray-700">
          <h2 className="font-semibold text-gray-200">Current Readings</h2>
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-gray-500 text-left border-b border-gray-700">
              <th className="px-5 py-2">Server</th>
              <th className="px-4 py-2">Type</th>
              <th className="px-4 py-2 text-right">RPS</th>
              <th className="px-4 py-2 text-right">Error %</th>
              <th className="px-4 py-2 text-right">Latency ms</th>
            </tr>
          </thead>
          <tbody>
            {(current ?? []).map(s => (
              <tr key={s.id} className="border-b border-gray-700/50">
                <td className="px-5 py-2 font-mono text-gray-300 text-xs">{s.name}</td>
                <td className="px-4 py-2 text-gray-400">{s.service_type}</td>
                <td className="px-4 py-2 text-right text-gray-300">{s.requests_per_sec?.toFixed(1) ?? '—'}</td>
                <td className={`px-4 py-2 text-right font-mono ${(s.error_rate ?? 0) > 10 ? 'text-red-400' : (s.error_rate ?? 0) > 3 ? 'text-yellow-400' : 'text-green-400'}`}>
                  {s.error_rate?.toFixed(2) ?? '—'}%
                </td>
                <td className={`px-4 py-2 text-right font-mono ${(s.latency_ms ?? 0) > 1000 ? 'text-red-400' : (s.latency_ms ?? 0) > 300 ? 'text-yellow-400' : 'text-green-400'}`}>
                  {s.latency_ms?.toFixed(0) ?? '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
