/**
 * UserDetailPage — full profile, session history, event log, and anomaly findings
 * for a single user.  Accessed via /users/:userId.
 */
import { useParams, Link } from 'react-router-dom'
import { usePolling } from '../hooks/usePolling'

const SEV_BADGE = {
  critical: 'bg-red-600 text-white',
  high:     'bg-orange-500 text-white',
  medium:   'bg-yellow-600 text-white',
  low:      'bg-gray-600 text-gray-200',
}

const PLAN_BADGE = {
  enterprise: 'bg-purple-900 text-purple-300',
  pro:        'bg-blue-900 text-blue-300',
  free:       'bg-gray-700 text-gray-400',
}

function duration(login, logout) {
  const end = logout ? new Date(logout) : new Date()
  const ms  = end - new Date(login)
  const m   = Math.floor(ms / 60_000)
  if (m < 60) return `${m}m`
  return `${Math.floor(m / 60)}h ${m % 60}m`
}

export default function UserDetailPage() {
  const { userId }        = useParams()
  const { data, loading, error } = usePolling(`/api/users/${userId}`, 10_000)

  if (error) {
    return (
      <div className="bg-red-950 border border-red-700 rounded-lg p-6 text-red-300">
        Failed to load user: {error}
        {' '}<Link to="/users" className="underline text-red-400">← back</Link>
      </div>
    )
  }

  if (!data) {
    return <div className="text-gray-600 text-sm">Loading…</div>
  }

  const unresolved = (data.findings ?? []).filter(f => !f.resolved)
  const resolved   = (data.findings ?? []).filter(f =>  f.resolved)

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Back link */}
      <Link to="/users" className="text-gray-500 text-sm hover:text-gray-300">
        ← Users
      </Link>

      {/* Profile card */}
      <div className="bg-gray-800 rounded-xl border border-gray-700 p-6">
        <div className="flex items-start justify-between flex-wrap gap-4">
          <div>
            <div className="flex items-center gap-3 mb-1">
              <h1 className="text-2xl font-bold text-white">{data.username}</h1>
              {!data.is_active && (
                <span className="text-xs px-2 py-0.5 rounded-full bg-gray-700 text-gray-500">inactive</span>
              )}
            </div>
            <p className="text-gray-400 text-sm">{data.email}</p>
          </div>
          <div className="flex flex-col items-end gap-2">
            {data.tenant && (
              <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${PLAN_BADGE[data.plan] ?? PLAN_BADGE.free}`}>
                {data.tenant} · {data.plan}
              </span>
            )}
            {unresolved.length > 0 && (
              <span className="text-xs px-2.5 py-1 rounded-full bg-red-700 text-red-100 font-medium">
                ⚠ {unresolved.length} open alert{unresolved.length > 1 ? 's' : ''}
              </span>
            )}
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-5 pt-5 border-t border-gray-700">
          <div>
            <p className="text-gray-500 text-xs">Department</p>
            <p className="text-gray-200 text-sm font-medium mt-0.5">{data.department ?? '—'}</p>
          </div>
          <div>
            <p className="text-gray-500 text-xs">Member since</p>
            <p className="text-gray-200 text-sm font-medium mt-0.5">
              {new Date(data.created_at).toLocaleDateString()}
            </p>
          </div>
          <div>
            <p className="text-gray-500 text-xs">Total findings</p>
            <p className={`text-sm font-bold mt-0.5 ${unresolved.length > 0 ? 'text-red-400' : 'text-gray-200'}`}>
              {(data.findings ?? []).length}
            </p>
          </div>
          <div>
            <p className="text-gray-500 text-xs">Known IPs</p>
            <p className="text-gray-200 text-sm font-medium mt-0.5">{(data.locations ?? []).length}</p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Known locations */}
        <div className="bg-gray-800 rounded-xl border border-gray-700">
          <div className="px-5 py-4 border-b border-gray-700">
            <h2 className="font-semibold text-gray-200 text-sm">Known Locations</h2>
          </div>
          <div className="divide-y divide-gray-700/50">
            {(data.locations ?? []).map((loc, i) => (
              <div key={i} className="px-5 py-2.5 flex items-center justify-between">
                <div>
                  <p className="font-mono text-gray-300 text-xs">{loc.ip_address}</p>
                  <p className="text-gray-500 text-xs">{loc.city} · {loc.region}</p>
                </div>
                {loc.is_primary && (
                  <span className="text-xs px-2 py-0.5 rounded-full bg-blue-900 text-blue-300">primary</span>
                )}
              </div>
            ))}
            {!data.locations?.length && (
              <p className="px-5 py-4 text-gray-600 text-sm">No known locations</p>
            )}
          </div>
        </div>

        {/* Recent sessions */}
        <div className="bg-gray-800 rounded-xl border border-gray-700">
          <div className="px-5 py-4 border-b border-gray-700">
            <h2 className="font-semibold text-gray-200 text-sm">Recent Sessions</h2>
          </div>
          <div className="overflow-auto max-h-60">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-gray-500 text-left border-b border-gray-700">
                  <th className="px-5 py-2">Login</th>
                  <th className="px-4 py-2">IP</th>
                  <th className="px-4 py-2">City</th>
                  <th className="px-4 py-2 text-right">Duration</th>
                </tr>
              </thead>
              <tbody>
                {(data.sessions ?? []).map(s => (
                  <tr key={s.session_id} className={`border-b border-gray-700/40 ${s.active ? 'bg-green-950/20' : ''}`}>
                    <td className="px-5 py-2 font-mono text-gray-400">
                      {new Date(s.login_time).toLocaleString([], { month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' })}
                    </td>
                    <td className="px-4 py-2 font-mono text-gray-400">{s.ip_address}</td>
                    <td className="px-4 py-2 text-gray-500">{s.city}</td>
                    <td className="px-4 py-2 text-right font-mono text-gray-400">
                      {s.active
                        ? <span className="text-green-400">active</span>
                        : duration(s.login_time, s.logout_time)
                      }
                    </td>
                  </tr>
                ))}
                {!data.sessions?.length && (
                  <tr><td colSpan={4} className="px-5 py-4 text-gray-600">No sessions found</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Anomaly findings */}
      {(data.findings ?? []).length > 0 && (
        <div className="bg-gray-800 rounded-xl border border-gray-700">
          <div className="px-5 py-4 border-b border-gray-700">
            <h2 className="font-semibold text-gray-200 text-sm">
              Anomaly Findings
              {unresolved.length > 0 && (
                <span className="ml-2 text-red-400">{unresolved.length} open</span>
              )}
            </h2>
          </div>
          <div className="overflow-auto max-h-64">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 text-left border-b border-gray-700">
                  <th className="px-5 py-2">Detected</th>
                  <th className="px-4 py-2">Severity</th>
                  <th className="px-4 py-2">Type</th>
                  <th className="px-4 py-2">Description</th>
                </tr>
              </thead>
              <tbody>
                {(data.findings ?? []).map(f => (
                  <tr key={f.id} className={`border-b border-gray-700/40 ${f.resolved ? 'opacity-50' : ''}`}>
                    <td className="px-5 py-2 text-gray-500 text-xs font-mono whitespace-nowrap">
                      {new Date(f.detected_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-2">
                      <span className={`text-xs font-bold uppercase px-2 py-0.5 rounded ${SEV_BADGE[f.severity] ?? ''}`}>
                        {f.severity}
                      </span>
                    </td>
                    <td className="px-4 py-2 text-gray-300 text-xs whitespace-nowrap">
                      {f.finding_type.replace(/_/g, ' ')}
                    </td>
                    <td className="px-4 py-2 text-gray-400 text-xs max-w-xs truncate">
                      {f.description}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Recent events */}
      <div className="bg-gray-800 rounded-xl border border-gray-700">
        <div className="px-5 py-4 border-b border-gray-700">
          <h2 className="font-semibold text-gray-200 text-sm">Recent Activity</h2>
        </div>
        <div className="overflow-auto max-h-64">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-gray-500 text-left border-b border-gray-700">
                <th className="px-5 py-2">Time</th>
                <th className="px-4 py-2">Event</th>
                <th className="px-4 py-2">Resource</th>
              </tr>
            </thead>
            <tbody>
              {(data.events ?? []).map((e, i) => (
                <tr key={i} className="border-b border-gray-700/40">
                  <td className="px-5 py-2 font-mono text-gray-500">
                    {new Date(e.time).toLocaleTimeString()}
                  </td>
                  <td className="px-4 py-2">
                    <span className="px-1.5 py-0.5 rounded bg-gray-700 text-gray-300">
                      {e.event_type}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-gray-400 truncate max-w-xs">{e.resource}</td>
                </tr>
              ))}
              {!data.events?.length && (
                <tr><td colSpan={3} className="px-5 py-4 text-gray-600">No events found</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
