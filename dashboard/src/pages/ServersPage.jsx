import { useState, useEffect, useRef } from 'react'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ReferenceLine, ResponsiveContainer,
} from 'recharts'
import { usePolling } from '../hooks/usePolling'

const STATUS_DOT = {
  healthy:   'bg-green-400',
  warning:   'bg-yellow-400',
  critical:  'bg-red-500 animate-pulse',
  recovered: 'bg-blue-400',
}

const STATUS_COLOR_SVG = {
  healthy:   '#4ade80',
  warning:   '#facc15',
  critical:  '#f87171',
  recovered: '#60a5fa',
}

const MINUTES_OPTIONS = [15, 30, 60, 120]

// ── Metric Chart ──────────────────────────────────────────────────────────────

function MetricChart({ title, dataKey, data, unit, color, warningLine, criticalLine, domain }) {
  const formatted = (data ?? []).map(r => ({
    ...r,
    time: new Date(r.time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
  }))

  return (
    <div className="bg-gray-800 rounded-xl border border-gray-700 p-4">
      <h3 className="text-sm font-medium text-gray-300 mb-3">{title}</h3>
      {formatted.length > 0 ? (
        <ResponsiveContainer width="100%" height={180}>
          <LineChart data={formatted} margin={{ top: 4, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
            <XAxis dataKey="time" tick={{ fill: '#6b7280', fontSize: 10 }} interval="preserveStartEnd" />
            <YAxis domain={domain ?? [0, 100]} tick={{ fill: '#6b7280', fontSize: 10 }} unit={unit} width={44} />
            <Tooltip
              contentStyle={{ background: '#1f2937', border: '1px solid #374151', color: '#f3f4f6', fontSize: 12 }}
              formatter={v => [`${v.toFixed(1)}${unit}`, title]}
              labelStyle={{ color: '#9ca3af' }}
            />
            {warningLine != null && (
              <ReferenceLine y={warningLine} stroke="#fbbf24" strokeDasharray="4 2" strokeWidth={1} />
            )}
            {criticalLine != null && (
              <ReferenceLine y={criticalLine} stroke="#f87171" strokeDasharray="4 2" strokeWidth={1} />
            )}
            <Line type="monotone" dataKey={dataKey} stroke={color} dot={false} strokeWidth={2} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      ) : (
        <div className="h-44 flex items-center justify-center text-gray-600 text-sm">No data yet</div>
      )}
    </div>
  )
}

function StatPill({ label, value, unit, color }) {
  return (
    <div className="bg-gray-700/50 rounded-lg px-4 py-3 text-center">
      <p className="text-gray-500 text-xs mb-0.5">{label}</p>
      <p className={`text-xl font-bold font-mono ${color}`}>
        {value != null ? `${value.toFixed(1)}${unit}` : '—'}
      </p>
    </div>
  )
}

// ── Topology View ─────────────────────────────────────────────────────────────

/**
 * Layered SVG topology diagram.
 *
 * Layers (y-axis):
 *   0 — database      (bottom-most — foundation)
 *   1 — cache + auth  (shared services)
 *   2 — web           (front-facing)
 *   3 — worker        (background)
 *   4 — staging       (right-side isolated column)
 *
 * Nodes are positioned by layer and by count within the layer.
 * Edges are drawn as curved paths from upstream centre-bottom to downstream centre-top.
 */
function TopologyView({ topo }) {
  if (!topo) return <div className="flex items-center justify-center h-64 text-gray-600 text-sm">Loading topology…</div>

  const { nodes, edges } = topo
  if (!nodes?.length) return <div className="flex items-center justify-center h-64 text-gray-600 text-sm">No topology data yet</div>

  // Separate staging from production
  const production = nodes.filter(n => n.environment === 'production')
  const staging    = nodes.filter(n => n.environment === 'staging')

  // Group production nodes by layer
  const byLayer = {}
  for (const n of production) {
    const l = n.layer ?? 2
    if (!byLayer[l]) byLayer[l] = []
    byLayer[l].push(n)
  }

  const W = 760    // SVG canvas width
  const H = 420    // SVG canvas height
  const NODE_W = 100
  const NODE_H = 36
  const LAYER_Y = [340, 260, 180, 100]   // y-positions for layers 0–3
  const STAGING_X = 660

  // Compute (x, y) for each node.
  const pos = {}

  for (const [layer, group] of Object.entries(byLayer)) {
    const ly = LAYER_Y[parseInt(layer)] ?? 180
    const totalWidth = group.length * NODE_W + (group.length - 1) * 20
    const startX = Math.max(30, (STAGING_X - totalWidth) / 2)
    group.forEach((n, i) => {
      pos[n.name] = { x: startX + i * (NODE_W + 20), y: ly }
    })
  }

  // Staging nodes stacked on the right
  staging.forEach((n, i) => {
    pos[n.name] = { x: STAGING_X, y: 80 + i * 60 }
  })

  return (
    <div className="overflow-auto bg-gray-900 rounded-xl border border-gray-700 p-3">
      <svg width={W} height={H} className="block">
        <defs>
          <marker id="arrow" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto">
            <path d="M0,0 L8,4 L0,8 Z" fill="#4b5563" />
          </marker>
        </defs>

        {/* Edges */}
        {edges.map((e, i) => {
          const up = pos[e.upstream]
          const dn = pos[e.downstream]
          if (!up || !dn) return null
          const x1 = up.x + NODE_W / 2
          const y1 = up.y + NODE_H           // bottom of upstream
          const x2 = dn.x + NODE_W / 2
          const y2 = dn.y                     // top of downstream
          const cy1 = y1 + (y2 - y1) * 0.4
          const cy2 = y1 + (y2 - y1) * 0.6
          return (
            <path
              key={i}
              d={`M${x1},${y1} C${x1},${cy1} ${x2},${cy2} ${x2},${y2}`}
              stroke="#374151"
              strokeWidth={1.5}
              fill="none"
              markerEnd="url(#arrow)"
            />
          )
        })}

        {/* Staging separator */}
        <line x1={STAGING_X - 20} y1={20} x2={STAGING_X - 20} y2={H - 20} stroke="#374151" strokeDasharray="4 3" strokeWidth={1} />
        <text x={STAGING_X + NODE_W / 2} y={16} textAnchor="middle" fill="#4b5563" fontSize={10}>STAGING</text>

        {/* Layer labels */}
        {[
          [0, 'database'],
          [1, 'cache · auth'],
          [2, 'web'],
          [3, 'workers'],
        ].map(([layer, label]) => LAYER_Y[layer] !== undefined && (
          <text key={layer} x={8} y={LAYER_Y[layer] + NODE_H / 2 + 4} fill="#4b5563" fontSize={9} textAnchor="start">
            {label}
          </text>
        ))}

        {/* Nodes */}
        {nodes.map(n => {
          const p = pos[n.name]
          if (!p) return null
          const fill   = '#1f2937'
          const stroke = STATUS_COLOR_SVG[n.status] ?? '#6b7280'
          return (
            <g key={n.name}>
              <rect
                x={p.x} y={p.y}
                width={NODE_W} height={NODE_H}
                rx={6}
                fill={fill}
                stroke={stroke}
                strokeWidth={n.status === 'critical' ? 2 : 1.5}
              />
              {/* Status dot */}
              <circle cx={p.x + 10} cy={p.y + NODE_H / 2} r={4} fill={stroke} />
              {/* Server name (truncated) */}
              <text
                x={p.x + 18} y={p.y + NODE_H / 2 - 3}
                fill="#d1d5db" fontSize={9} fontFamily="monospace"
              >
                {n.name.length > 12 ? n.name.slice(0, 12) + '…' : n.name}
              </text>
              {/* Service type */}
              <text
                x={p.x + 18} y={p.y + NODE_H / 2 + 8}
                fill="#6b7280" fontSize={8}
              >
                {n.service_type}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function ServersPage() {
  const [selectedId, setSelectedId] = useState(null)
  const [minutes, setMinutes]       = useState(30)
  const [tab, setTab]               = useState('metrics')  // 'metrics' | 'topology'

  const { data: serverList } = usePolling('/api/servers', 5_000)
  const { data: topo }       = usePolling('/api/servers/topology', 10_000)

  useEffect(() => {
    if (serverList?.length && selectedId === null) {
      setSelectedId(serverList[0].id)
    }
  }, [serverList, selectedId])

  const metricsUrl = selectedId ? `/api/servers/${selectedId}/metrics?minutes=${minutes}` : null

  const [metricsData, setMetricsData] = useState(null)
  const intervalRef = useRef(null)

  useEffect(() => {
    if (!metricsUrl) return
    setMetricsData(null)
    const fetchMetrics = async () => {
      try {
        const res  = await fetch(metricsUrl)
        const data = await res.json()
        setMetricsData(data)
      } catch (_) {}
    }
    fetchMetrics()
    intervalRef.current = setInterval(fetchMetrics, 5_000)
    return () => clearInterval(intervalRef.current)
  }, [metricsUrl])

  const selected = serverList?.find(s => s.id === selectedId)

  const grouped = {}
  if (serverList) {
    serverList.forEach(s => {
      if (!grouped[s.environment]) grouped[s.environment] = []
      grouped[s.environment].push(s)
    })
  }

  const cpuColor     = (selected?.cpu_percent     ?? 0) >= 90 ? '#f87171' : (selected?.cpu_percent     ?? 0) >= 75 ? '#fbbf24' : '#60a5fa'
  const memColor     = (selected?.memory_percent   ?? 0) >= 90 ? '#f87171' : (selected?.memory_percent   ?? 0) >= 75 ? '#fbbf24' : '#34d399'
  const diskColor    = (selected?.disk_percent     ?? 0) >= 90 ? '#f87171' : (selected?.disk_percent     ?? 0) >= 75 ? '#fbbf24' : '#a78bfa'
  const networkColor = '#fb923c'

  return (
    <div className="flex gap-4 h-full">
      {/* ── Server list sidebar ───────────────────────────────────────── */}
      <div className="w-52 shrink-0 bg-gray-800 rounded-xl border border-gray-700 overflow-auto">
        <div className="px-4 py-3 border-b border-gray-700">
          <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide">Servers</p>
        </div>
        {Object.entries(grouped).map(([env, list]) => (
          <div key={env}>
            <p className="px-4 pt-3 pb-1 text-xs text-gray-600 uppercase tracking-wide">{env}</p>
            {list.map(s => (
              <button
                key={s.id}
                onClick={() => { setSelectedId(s.id); setTab('metrics') }}
                className={`w-full text-left px-4 py-2.5 flex items-center gap-2 transition-colors ${
                  s.id === selectedId && tab === 'metrics'
                    ? 'bg-blue-600/20 border-l-2 border-blue-500'
                    : 'hover:bg-gray-700 border-l-2 border-transparent'
                }`}
              >
                <span className={`w-2 h-2 shrink-0 rounded-full ${STATUS_DOT[s.status] ?? 'bg-gray-500'}`} />
                <span className="text-xs text-gray-300 truncate">{s.name}</span>
              </button>
            ))}
          </div>
        ))}
      </div>

      {/* ── Main content ─────────────────────────────────────────────── */}
      <div className="flex-1 min-w-0 space-y-4">
        {/* Tab bar */}
        <div className="flex gap-2">
          <button
            onClick={() => setTab('metrics')}
            className={`px-4 py-2 rounded text-sm font-medium transition-colors ${
              tab === 'metrics' ? 'bg-blue-600 text-white' : 'bg-gray-700 text-gray-400 hover:bg-gray-600'
            }`}
          >
            Metrics
          </button>
          <button
            onClick={() => setTab('topology')}
            className={`px-4 py-2 rounded text-sm font-medium transition-colors ${
              tab === 'topology' ? 'bg-blue-600 text-white' : 'bg-gray-700 text-gray-400 hover:bg-gray-600'
            }`}
          >
            Topology
          </button>
        </div>

        {/* Topology tab */}
        {tab === 'topology' && (
          <div className="space-y-3">
            <h2 className="text-lg font-bold text-white">Service Dependency Topology</h2>
            <p className="text-gray-500 text-xs">
              Production dependency graph — arrows flow from upstream (provider) to downstream (consumer).
              Node border colour reflects current health status.
            </p>
            <TopologyView topo={topo} />
          </div>
        )}

        {/* Metrics tab */}
        {tab === 'metrics' && selected && (
          <>
            {/* Header */}
            <div className="flex items-center justify-between flex-wrap gap-3">
              <div>
                <h1 className="text-xl font-bold text-white font-mono">{selected.name}</h1>
                <p className="text-gray-400 text-sm">
                  {selected.service_type} · {selected.environment}
                  {selected.is_degraded && (
                    <span className="ml-2 text-yellow-400 text-xs font-medium">⚠ degraded</span>
                  )}
                </p>
              </div>
              <div className="flex gap-2">
                {MINUTES_OPTIONS.map(m => (
                  <button
                    key={m}
                    onClick={() => setMinutes(m)}
                    className={`px-3 py-1.5 rounded text-sm transition-colors ${
                      minutes === m ? 'bg-blue-600 text-white' : 'bg-gray-700 text-gray-400 hover:bg-gray-600'
                    }`}
                  >
                    {m}m
                  </button>
                ))}
              </div>
            </div>

            {/* Current readings */}
            <div className="grid grid-cols-4 gap-3">
              <StatPill label="CPU"     value={selected.cpu_percent}     unit="%" color={cpuColor}     />
              <StatPill label="Memory"  value={selected.memory_percent}  unit="%" color={memColor}     />
              <StatPill label="Disk"    value={selected.disk_percent}    unit="%" color={diskColor}    />
              <StatPill label="Network" value={selected.network_io_mbps} unit=" Mbps" color={networkColor} />
            </div>

            {/* Charts grid */}
            <div className="grid grid-cols-2 gap-4">
              <MetricChart title="CPU %"        dataKey="cpu_percent"     data={metricsData} unit="%" color={cpuColor}     warningLine={75} criticalLine={90} />
              <MetricChart title="Memory %"     dataKey="memory_percent"  data={metricsData} unit="%" color={memColor}     warningLine={75} criticalLine={90} />
              <MetricChart title="Disk %"       dataKey="disk_percent"    data={metricsData} unit="%" color={diskColor}    warningLine={75} criticalLine={90} />
              <MetricChart title="Network I/O"  dataKey="network_io_mbps" data={metricsData} unit=" Mbps" color={networkColor} domain={[0, 'auto']} />
            </div>
          </>
        )}

        {tab === 'metrics' && !selected && (
          <div className="flex items-center justify-center h-64 text-gray-600">
            Select a server from the list
          </div>
        )}
      </div>
    </div>
  )
}
