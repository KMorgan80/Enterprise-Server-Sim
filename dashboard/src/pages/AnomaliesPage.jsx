import { useState } from 'react'
import { usePolling } from '../hooks/usePolling'

const SEV_BADGE = {
  critical: 'bg-red-600 text-white',
  high:     'bg-orange-500 text-white',
  medium:   'bg-yellow-600 text-white',
  low:      'bg-gray-600 text-gray-200',
}

const SEV_ORDER = { critical: 0, high: 1, medium: 2, low: 3 }

// Heatmap cell colours: intensity based on count as a fraction of max.
function heatColor(count, maxCount) {
  if (maxCount === 0 || count === 0) return 'bg-gray-700/40'
  const ratio = count / maxCount
  if (ratio >= 0.75) return 'bg-red-600'
  if (ratio >= 0.50) return 'bg-orange-500'
  if (ratio >= 0.25) return 'bg-yellow-600'
  return 'bg-yellow-900'
}

const DAY_LABELS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const HOURS      = Array.from({ length: 24 }, (_, i) => i)

function AnomalyHeatmap({ days = 30 }) {
  const { data } = usePolling(`/api/anomalies/heatmap?days=${days}`, 30_000)

  // Build a lookup: dow → hour → {count, severity_max}
  const grid = {}
  for (const cell of (data?.cells ?? [])) {
    if (!grid[cell.dow]) grid[cell.dow] = {}
    grid[cell.dow][cell.hour] = cell
  }

  const maxCount = data?.max_count ?? 0

  return (
    <div className="bg-gray-800 rounded-xl border border-gray-700 p-5">
      <div className="flex items-center justify-between mb-4">
        <h2 className="font-semibold text-gray-200">Anomaly Heatmap</h2>
        <span className="text-xs text-gray-500">last {days} days · UTC hour × day of week</span>
      </div>

      <div className="overflow-x-auto">
        <div className="min-w-max">
          {/* Hour axis */}
          <div className="flex mb-1 ml-8">
            {HOURS.map(h => (
              <div key={h} className="w-5 text-center text-[9px] text-gray-600 shrink-0">
                {h % 6 === 0 ? h : ''}
              </div>
            ))}
          </div>

          {/* Rows: one per day */}
          {DAY_LABELS.map((day, dow) => (
            <div key={dow} className="flex items-center mb-0.5">
              <span className="w-8 text-right pr-2 text-xs text-gray-500 shrink-0">{day}</span>
              {HOURS.map(h => {
                const cell  = grid[dow]?.[h]
                const count = cell?.count ?? 0
                const tip   = count ? `${count} anomal${count === 1 ? 'y' : 'ies'} (${cell?.severity_max})` : 'none'
                return (
                  <div
                    key={h}
                    title={tip}
                    className={`w-5 h-5 rounded-sm shrink-0 mr-0.5 cursor-default transition-opacity hover:opacity-80 ${heatColor(count, maxCount)}`}
                  />
                )
              })}
            </div>
          ))}
        </div>
      </div>

      {/* Legend */}
      <div className="flex items-center gap-3 mt-3 text-xs text-gray-500">
        <span>Low</span>
        <div className="flex gap-0.5">
          {['bg-yellow-900','bg-yellow-600','bg-orange-500','bg-red-600'].map(c => (
            <div key={c} className={`w-4 h-3 rounded-sm ${c}`} />
          ))}
        </div>
        <span>High</span>
        <span className="ml-auto">max: {maxCount}</span>
      </div>
    </div>
  )
}

export default function AnomaliesPage() {
  const [showResolved, setShowResolved] = useState(false)
  const [sevFilter, setSevFilter]       = useState('')
  const [resolving, setResolving]       = useState(new Set())

  const url = `/api/anomalies?resolved=${showResolved}${sevFilter ? `&severity=${sevFilter}` : ''}&limit=200`
  const { data: findings, error } = usePolling(url, 8_000)

  const sorted = (findings ?? []).slice().sort(
    (a, b) => (SEV_ORDER[a.severity] ?? 9) - (SEV_ORDER[b.severity] ?? 9)
  )

  const resolve = async (id) => {
    setResolving(prev => new Set([...prev, id]))
    try {
      await fetch(`/api/anomalies/${id}/resolve`, { method: 'PATCH' })
    } finally {
      setResolving(prev => { const s = new Set(prev); s.delete(id); return s })
    }
  }

  const counts = (findings ?? []).reduce((acc, f) => {
    acc[f.severity] = (acc[f.severity] ?? 0) + 1
    return acc
  }, {})

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-white">Anomaly Findings</h1>

      {/* Heatmap */}
      <AnomalyHeatmap days={30} />

      {/* Summary + filters */}
      <div className="flex flex-wrap items-center gap-3">
        {['critical','high','medium','low'].map(s => (
          <button
            key={s}
            onClick={() => setSevFilter(prev => prev === s ? '' : s)}
            className={`px-3 py-1.5 rounded text-sm font-medium transition-colors ${
              sevFilter === s ? SEV_BADGE[s] : 'bg-gray-700 text-gray-400 hover:bg-gray-600'
            }`}
          >
            {s.charAt(0).toUpperCase() + s.slice(1)}
            {counts[s] !== undefined && (
              <span className="ml-1.5 bg-black/20 px-1.5 py-0.5 rounded-full text-xs">{counts[s]}</span>
            )}
          </button>
        ))}
        <div className="ml-auto flex items-center gap-2">
          <label className="text-gray-400 text-sm">Show resolved</label>
          <input
            type="checkbox"
            checked={showResolved}
            onChange={e => setShowResolved(e.target.checked)}
            className="w-4 h-4 accent-blue-500"
          />
        </div>
      </div>

      {error && (
        <div className="bg-red-950 border border-red-700 rounded-lg px-4 py-3 text-red-300 text-sm">
          Failed to load findings: {error}
        </div>
      )}

      <div className="bg-gray-800 rounded-xl border border-gray-700 overflow-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-gray-500 text-left border-b border-gray-700">
              <th className="px-5 py-3">Detected</th>
              <th className="px-4 py-3">Severity</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Entity</th>
              <th className="px-4 py-3">Description</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map(f => (
              <tr key={f.id} className={`border-b border-gray-700/50 ${f.resolved ? 'opacity-40' : ''}`}>
                <td className="px-5 py-3 text-gray-500 text-xs font-mono whitespace-nowrap">
                  {new Date(f.detected_at).toLocaleString()}
                </td>
                <td className="px-4 py-3">
                  <span className={`text-xs font-bold uppercase px-2 py-0.5 rounded ${SEV_BADGE[f.severity] ?? 'bg-gray-700 text-gray-300'}`}>
                    {f.severity}
                  </span>
                </td>
                <td className="px-4 py-3 text-gray-300 text-xs whitespace-nowrap">
                  {f.finding_type.replace(/_/g, ' ')}
                </td>
                <td className="px-4 py-3 text-gray-400 text-xs">
                  {f.entity_type} {f.entity_id != null ? `#${f.entity_id}` : ''}
                </td>
                <td className="px-4 py-3 text-gray-300 text-xs max-w-sm">{f.description}</td>
                <td className="px-4 py-3 text-right">
                  {!f.resolved && (
                    <button
                      onClick={() => resolve(f.id)}
                      disabled={resolving.has(f.id)}
                      className="text-xs px-3 py-1 rounded bg-gray-700 text-gray-300 hover:bg-gray-600 disabled:opacity-50 transition-colors"
                    >
                      {resolving.has(f.id) ? '…' : 'Resolve'}
                    </button>
                  )}
                  {f.resolved && <span className="text-xs text-gray-600">resolved</span>}
                </td>
              </tr>
            ))}
            {!sorted.length && (
              <tr>
                <td colSpan={6} className="px-5 py-12 text-center text-gray-600">
                  No findings match your filters
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
