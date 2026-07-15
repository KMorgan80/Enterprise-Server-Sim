import { usePolling } from '../hooks/usePolling'
import LiveFeed from '../components/LiveFeed'

const STATUS_COLOR = {
  healthy:   'text-green-400',
  warning:   'text-yellow-400',
  critical:  'text-red-400',
  recovered: 'text-blue-400',
}

const STATUS_DOT = {
  healthy:   'bg-green-400',
  warning:   'bg-yellow-400',
  critical:  'bg-red-500 animate-pulse',
  recovered: 'bg-blue-400',
}

const SEV_COLOR = {
  critical: 'text-red-400 border-red-700 bg-red-950/30',
  warning:  'text-yellow-400 border-yellow-700 bg-yellow-950/20',
}

function StatCard({ label, value, sub, color = 'text-white' }) {
  return (
    <div className="bg-gray-800 rounded-xl p-5 border border-gray-700">
      <p className="text-gray-400 text-sm mb-1">{label}</p>
      <p className={`text-3xl font-bold ${color}`}>{value ?? '—'}</p>
      {sub && <p className="text-gray-500 text-xs mt-1">{sub}</p>}
    </div>
  )
}

function IncidentRow({ incident }) {
  const colors = SEV_COLOR[incident.severity] ?? 'text-orange-400 border-orange-700'
  const age    = Math.round((Date.now() - new Date(incident.opened_at)) / 60_000)
  return (
    <div className={`flex items-center gap-3 px-4 py-2.5 border-b border-gray-700/50 text-sm ${incident.severity === 'critical' ? 'bg-red-950/10' : ''}`}>
      <span className={`text-xs font-bold uppercase px-2 py-0.5 rounded border ${colors}`}>
        {incident.severity}
      </span>
      <span className="font-mono text-gray-300 text-xs">{incident.server_name}</span>
      <span className="text-gray-500 text-xs">{incident.service_type} · {incident.environment}</span>
      {incident.triggered_by && (
        <span className="text-gray-600 text-xs">via {incident.triggered_by}</span>
      )}
      <span className="ml-auto text-gray-500 text-xs font-mono shrink-0">{age}m ago</span>
    </div>
  )
}

export default function OverviewPage() {
  const { data: summary   } = usePolling('/api/overview/summary',       5_000)
  const { data: health    } = usePolling('/api/overview/server-health', 5_000)
  const { data: logins    } = usePolling('/api/overview/recent-logins', 5_000)
  const { data: incidents } = usePolling('/api/incidents',              6_000)

  const healthCounts = (health ?? []).reduce((acc, s) => {
    acc[s.status] = (acc[s.status] ?? 0) + 1
    return acc
  }, {})

  const criticalIncidents = (incidents ?? []).filter(i => i.severity === 'critical')
  const warningIncidents  = (incidents ?? []).filter(i => i.severity === 'warning')

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-white">Overview</h1>

      {/* Stat cards */}
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard
          label="Active Users"
          value={summary?.active_users}
          color="text-blue-400"
        />
        <StatCard
          label="Active Developers"
          value={summary?.active_devs}
          color="text-purple-400"
        />
        <StatCard
          label="Open Alerts"
          value={summary?.unresolved_anomalies}
          color={summary?.critical_alerts > 0 ? 'text-red-400' : 'text-green-400'}
          sub={summary?.critical_alerts > 0 ? `${summary.critical_alerts} critical` : 'none critical'}
        />
        <StatCard
          label="Server Health"
          value={`${healthCounts.healthy ?? 0} / ${(health ?? []).length}`}
          color="text-green-400"
          sub={
            healthCounts.critical
              ? `${healthCounts.critical} critical`
              : healthCounts.warning
                ? `${healthCounts.warning} degraded`
                : 'all healthy'
          }
        />
      </div>

      {/* Open incidents banner (only shown when incidents exist) */}
      {(incidents ?? []).length > 0 && (
        <div className="bg-gray-800 rounded-xl border border-gray-700 overflow-hidden">
          <div className="px-5 py-3 border-b border-gray-700 flex items-center justify-between">
            <h2 className="font-semibold text-gray-200 flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
              Open Incidents
              <span className="ml-1 text-red-400 font-bold">{(incidents ?? []).length}</span>
            </h2>
            <div className="flex gap-3 text-xs text-gray-500">
              {criticalIncidents.length > 0 && (
                <span className="text-red-400">{criticalIncidents.length} critical</span>
              )}
              {warningIncidents.length > 0 && (
                <span className="text-yellow-400">{warningIncidents.length} warning</span>
              )}
            </div>
          </div>
          <div className="max-h-40 overflow-auto">
            {(incidents ?? []).map(i => <IncidentRow key={i.id} incident={i} />)}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Server health table */}
        <div className="bg-gray-800 rounded-xl border border-gray-700">
          <div className="px-5 py-4 border-b border-gray-700">
            <h2 className="font-semibold text-gray-200">Server Status</h2>
          </div>
          <div className="overflow-auto max-h-80">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 text-left border-b border-gray-700">
                  <th className="px-5 py-2">Server</th>
                  <th className="px-4 py-2">Type</th>
                  <th className="px-4 py-2">Env</th>
                  <th className="px-4 py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {(health ?? []).map(s => (
                  <tr key={s.id} className="border-b border-gray-700/50 hover:bg-gray-750">
                    <td className="px-5 py-2 font-mono text-gray-300 text-xs">{s.name}</td>
                    <td className="px-4 py-2 text-gray-400">{s.service_type}</td>
                    <td className="px-4 py-2">
                      <span className={`text-xs px-2 py-0.5 rounded-full ${s.environment === 'production' ? 'bg-blue-900 text-blue-300' : 'bg-gray-700 text-gray-400'}`}>
                        {s.environment}
                      </span>
                    </td>
                    <td className="px-4 py-2">
                      <span className={`flex items-center gap-1.5 ${STATUS_COLOR[s.status] ?? 'text-gray-400'}`}>
                        <span className={`w-2 h-2 rounded-full inline-block ${STATUS_DOT[s.status] ?? 'bg-gray-400'}`} />
                        {s.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Recent logins */}
        <div className="bg-gray-800 rounded-xl border border-gray-700">
          <div className="px-5 py-4 border-b border-gray-700">
            <h2 className="font-semibold text-gray-200">Recent Login Events</h2>
          </div>
          <div className="overflow-auto max-h-80">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 text-left border-b border-gray-700">
                  <th className="px-5 py-2">Time</th>
                  <th className="px-4 py-2">User</th>
                  <th className="px-4 py-2">Location</th>
                  <th className="px-4 py-2">Result</th>
                </tr>
              </thead>
              <tbody>
                {(logins ?? []).map((e, i) => (
                  <tr key={i} className={`border-b border-gray-700/50 ${!e.success ? 'bg-red-950/20' : ''}`}>
                    <td className="px-5 py-2 text-gray-500 text-xs font-mono">
                      {new Date(e.time).toLocaleTimeString()}
                    </td>
                    <td className="px-4 py-2 text-gray-300">{e.username}</td>
                    <td className="px-4 py-2 text-gray-500 text-xs">{e.city}, {e.region?.split(',')[0]}</td>
                    <td className="px-4 py-2">
                      {e.success
                        ? <span className="text-green-400 text-xs">✓ ok</span>
                        : <span className="text-red-400 text-xs">✗ {e.failure_reason}</span>
                      }
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Live event feed (full width) */}
      <div style={{ height: 360 }}>
        <LiveFeed maxEvents={50} />
      </div>
    </div>
  )
}
