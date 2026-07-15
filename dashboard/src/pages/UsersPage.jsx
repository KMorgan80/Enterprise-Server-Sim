import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ResponsiveContainer,
} from 'recharts'
import { usePolling } from '../hooks/usePolling'

function duration(loginTime) {
  const ms = Date.now() - new Date(loginTime).getTime()
  const m  = Math.floor(ms / 60_000)
  if (m < 60) return `${m}m`
  return `${Math.floor(m / 60)}h ${m % 60}m`
}

const PLAN_BADGE = {
  enterprise: 'bg-purple-900 text-purple-300',
  pro:        'bg-blue-900 text-blue-300',
  free:       'bg-gray-700 text-gray-400',
}

export default function UsersPage() {
  const [tenantFilter, setTenantFilter] = useState('')

  const { data: sessions } = usePolling('/api/users/sessions',            5_000)
  const { data: events   } = usePolling('/api/users/events?limit=50',     5_000)
  const { data: deptData } = usePolling('/api/users/department-activity', 10_000)
  const { data: tenants  } = usePolling('/api/tenants',                   15_000)
  const { data: userList } = usePolling(
    tenantFilter ? `/api/users/list?tenant_id=${tenantFilter}` : '/api/users/list',
    10_000
  )
  const { data: tenantActivity } = usePolling('/api/tenants/activity', 10_000)

  // Filter sessions by selected tenant (match tenant name in session)
  const filteredSessions = tenantFilter
    ? (sessions ?? []).filter(s => {
        const t = (tenants ?? []).find(t => t.id === parseInt(tenantFilter))
        return t && s.tenant === t.name
      })
    : (sessions ?? [])

  const eventKeys = deptData
    ? [...new Set(deptData.flatMap(d => Object.keys(d).filter(k => k !== 'department' && k !== 'total')))]
    : []

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1 className="text-2xl font-bold text-white">
          Users
          <span className="ml-3 text-base font-normal text-gray-400">
            {filteredSessions.length} active session{filteredSessions.length !== 1 ? 's' : ''}
          </span>
        </h1>

        {/* Tenant filter */}
        <div className="flex items-center gap-2">
          <label className="text-sm text-gray-400">Tenant:</label>
          <select
            value={tenantFilter}
            onChange={e => setTenantFilter(e.target.value)}
            className="bg-gray-700 border border-gray-600 rounded px-3 py-1.5 text-gray-200 text-sm focus:outline-none focus:border-blue-500"
          >
            <option value="">All tenants</option>
            {(tenants ?? []).map(t => (
              <option key={t.id} value={t.id}>
                {t.name} ({t.plan})
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Tenant activity overview */}
      {!tenantFilter && (tenantActivity ?? []).length > 0 && (
        <div className="grid grid-cols-2 xl:grid-cols-5 gap-3">
          {(tenantActivity ?? []).map(t => (
            <div key={t.id} className="bg-gray-800 rounded-xl border border-gray-700 p-4">
              <div className="flex items-start justify-between gap-1 mb-2">
                <p className="text-gray-200 text-sm font-medium truncate">{t.name}</p>
                <span className={`text-xs px-1.5 py-0.5 rounded-full shrink-0 ${PLAN_BADGE[t.plan] ?? 'bg-gray-700 text-gray-400'}`}>
                  {t.plan}
                </span>
              </div>
              <p className="text-2xl font-bold text-blue-400">{t.event_count}</p>
              <p className="text-gray-500 text-xs mt-0.5">events · {t.active_sessions} active</p>
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Active sessions */}
        <div className="bg-gray-800 rounded-xl border border-gray-700">
          <div className="px-5 py-4 border-b border-gray-700">
            <h2 className="font-semibold text-gray-200">Active Sessions</h2>
          </div>
          <div className="overflow-auto max-h-80">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 text-left border-b border-gray-700">
                  <th className="px-5 py-2">User</th>
                  <th className="px-4 py-2">Dept</th>
                  <th className="px-4 py-2">Tenant</th>
                  <th className="px-4 py-2">Location</th>
                  <th className="px-4 py-2 text-right">Duration</th>
                </tr>
              </thead>
              <tbody>
                {filteredSessions.map(s => (
                  <tr key={s.session_id} className="border-b border-gray-700/50 hover:bg-gray-750">
                    <td className="px-5 py-2">
                      <Link
                        to={`/users/${s.user_id}`}
                        className="text-blue-400 hover:text-blue-300 hover:underline"
                      >
                        {s.username}
                      </Link>
                    </td>
                    <td className="px-4 py-2 text-gray-400 text-xs">{s.department}</td>
                    <td className="px-4 py-2 text-gray-500 text-xs">{s.tenant ?? '—'}</td>
                    <td className="px-4 py-2 text-gray-500 text-xs">{s.city}</td>
                    <td className="px-4 py-2 text-right text-gray-400 font-mono text-xs">
                      {duration(s.login_time)}
                    </td>
                  </tr>
                ))}
                {!filteredSessions.length && (
                  <tr>
                    <td colSpan={5} className="px-5 py-6 text-center text-gray-600">No active sessions</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Department activity chart */}
        <div className="bg-gray-800 rounded-xl border border-gray-700 p-5">
          <h2 className="font-semibold text-gray-200 mb-4">Department Activity (last hour)</h2>
          {deptData?.length ? (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={deptData} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                <XAxis dataKey="department" tick={{ fill: '#6b7280', fontSize: 11 }} />
                <YAxis tick={{ fill: '#6b7280', fontSize: 11 }} />
                <Tooltip contentStyle={{ background: '#1f2937', border: '1px solid #374151', color: '#f3f4f6' }} />
                <Legend wrapperStyle={{ color: '#9ca3af', fontSize: 12 }} />
                {eventKeys.slice(0, 6).map((k, i) => (
                  <Bar key={k} dataKey={k} stackId="a"
                    fill={`hsl(${i * 55}, 60%, 55%)`} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="text-gray-600 text-sm">No activity data yet</p>
          )}
        </div>
      </div>

      {/* User list (with tenant filter) */}
      {tenantFilter && (
        <div className="bg-gray-800 rounded-xl border border-gray-700">
          <div className="px-5 py-4 border-b border-gray-700">
            <h2 className="font-semibold text-gray-200">
              Users — {(tenants ?? []).find(t => t.id === parseInt(tenantFilter))?.name}
            </h2>
          </div>
          <div className="overflow-auto max-h-64">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 text-left border-b border-gray-700">
                  <th className="px-5 py-2">Username</th>
                  <th className="px-4 py-2">Email</th>
                  <th className="px-4 py-2">Dept</th>
                  <th className="px-4 py-2">Session</th>
                </tr>
              </thead>
              <tbody>
                {(userList ?? []).map(u => (
                  <tr key={u.id} className="border-b border-gray-700/50">
                    <td className="px-5 py-2">
                      <Link
                        to={`/users/${u.id}`}
                        className="text-blue-400 hover:text-blue-300 hover:underline"
                      >
                        {u.username}
                      </Link>
                    </td>
                    <td className="px-4 py-2 text-gray-500 text-xs">{u.email}</td>
                    <td className="px-4 py-2 text-gray-400 text-xs">{u.department}</td>
                    <td className="px-4 py-2">
                      <span className={`text-xs px-2 py-0.5 rounded-full ${u.active_session ? 'bg-green-900 text-green-300' : 'bg-gray-700 text-gray-500'}`}>
                        {u.active_session ? 'active' : 'offline'}
                      </span>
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
          <h2 className="font-semibold text-gray-200">Recent Events</h2>
        </div>
        <div className="overflow-auto max-h-80">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-gray-500 text-left border-b border-gray-700">
                <th className="px-5 py-2">Time</th>
                <th className="px-4 py-2">User</th>
                <th className="px-4 py-2">Dept</th>
                <th className="px-4 py-2">Event</th>
                <th className="px-4 py-2">Resource</th>
              </tr>
            </thead>
            <tbody>
              {(events ?? []).map((e, i) => (
                <tr key={i} className="border-b border-gray-700/50">
                  <td className="px-5 py-2 text-gray-500 text-xs font-mono">
                    {new Date(e.time).toLocaleTimeString()}
                  </td>
                  <td className="px-4 py-2 text-gray-300">{e.username}</td>
                  <td className="px-4 py-2 text-gray-500 text-xs">{e.department}</td>
                  <td className="px-4 py-2">
                    <span className="text-xs px-2 py-0.5 rounded-full bg-gray-700 text-gray-300">
                      {e.event_type}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-gray-400 text-xs truncate max-w-xs">{e.resource}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
