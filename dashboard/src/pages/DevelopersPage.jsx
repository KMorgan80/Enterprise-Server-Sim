import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, Cell,
} from 'recharts'
import { usePolling } from '../hooks/usePolling'

const TEAM_COLORS = { backend: '#60a5fa', frontend: '#34d399', devops: '#fbbf24' }
const TYPE_COLORS = { commit: '#60a5fa', deployment: '#f87171', config_change: '#fbbf24' }

const TYPE_BADGE = {
  commit:        'bg-blue-900 text-blue-300',
  deployment:    'bg-red-900 text-red-300',
  config_change: 'bg-yellow-900 text-yellow-300',
}

function duration(loginTime) {
  const m = Math.floor((Date.now() - new Date(loginTime).getTime()) / 60_000)
  if (m < 60) return `${m}m`
  return `${Math.floor(m / 60)}h ${m % 60}m`
}

export default function DevelopersPage() {
  const { data: sessions  } = usePolling('/api/developers/sessions',        5_000)
  const { data: events    } = usePolling('/api/developers/events?limit=50', 5_000)
  const { data: breakdown } = usePolling('/api/developers/event-breakdown', 15_000)

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-white">
        Developers
        <span className="ml-3 text-base font-normal text-gray-400">
          {sessions?.length ?? 0} online
        </span>
      </h1>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Active sessions */}
        <div className="bg-gray-800 rounded-xl border border-gray-700">
          <div className="px-5 py-4 border-b border-gray-700">
            <h2 className="font-semibold text-gray-200">Active Sessions</h2>
          </div>
          <div className="overflow-auto max-h-72">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 text-left border-b border-gray-700">
                  <th className="px-5 py-2">Developer</th>
                  <th className="px-4 py-2">Team</th>
                  <th className="px-4 py-2 text-right">Online</th>
                </tr>
              </thead>
              <tbody>
                {(sessions ?? []).map(s => (
                  <tr key={s.session_id} className="border-b border-gray-700/50">
                    <td className="px-5 py-2">
                      <p className="text-gray-300">{s.name}</p>
                      <p className="text-gray-500 text-xs font-mono">{s.username}</p>
                    </td>
                    <td className="px-4 py-2">
                      <span className={`text-xs px-2 py-0.5 rounded-full`}
                        style={{ color: TEAM_COLORS[s.team] ?? '#9ca3af' }}>
                        {s.team}
                      </span>
                    </td>
                    <td className="px-4 py-2 text-right text-gray-400 font-mono text-xs">
                      {duration(s.login_time)}
                    </td>
                  </tr>
                ))}
                {!sessions?.length && (
                  <tr><td colSpan={3} className="px-5 py-6 text-center text-gray-600">No active sessions</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Event type breakdown */}
        <div className="bg-gray-800 rounded-xl border border-gray-700 p-5">
          <h2 className="font-semibold text-gray-200 mb-4">Event Types (24h)</h2>
          {breakdown?.length ? (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={breakdown} layout="vertical" margin={{ top: 4, right: 16, bottom: 0, left: 40 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#374151" horizontal={false} />
                <XAxis type="number" tick={{ fill: '#6b7280', fontSize: 11 }} />
                <YAxis type="category" dataKey="event_type" tick={{ fill: '#9ca3af', fontSize: 12 }} width={90} />
                <Tooltip contentStyle={{ background: '#1f2937', border: '1px solid #374151', color: '#f3f4f6' }} />
                <Bar dataKey="count" radius={[0, 4, 4, 0]}>
                  {(breakdown ?? []).map((entry) => (
                    <Cell key={entry.event_type} fill={TYPE_COLORS[entry.event_type] ?? '#6b7280'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="text-gray-600 text-sm">No events in last 24h</p>
          )}
        </div>
      </div>

      {/* Recent events */}
      <div className="bg-gray-800 rounded-xl border border-gray-700">
        <div className="px-5 py-4 border-b border-gray-700">
          <h2 className="font-semibold text-gray-200">Recent Activity</h2>
        </div>
        <div className="overflow-auto max-h-96">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-gray-500 text-left border-b border-gray-700">
                <th className="px-5 py-2">Time</th>
                <th className="px-4 py-2">Developer</th>
                <th className="px-4 py-2">Type</th>
                <th className="px-4 py-2">Target</th>
                <th className="px-4 py-2">Description</th>
              </tr>
            </thead>
            <tbody>
              {(events ?? []).map((e, i) => (
                <tr key={i} className="border-b border-gray-700/50">
                  <td className="px-5 py-2 text-gray-500 text-xs font-mono">
                    {new Date(e.time).toLocaleTimeString()}
                  </td>
                  <td className="px-4 py-2">
                    <span className="text-gray-300">{e.username}</span>
                    <span className="text-gray-600 text-xs ml-1">({e.team})</span>
                  </td>
                  <td className="px-4 py-2">
                    <span className={`text-xs px-2 py-0.5 rounded-full ${TYPE_BADGE[e.event_type] ?? 'bg-gray-700 text-gray-300'}`}>
                      {e.event_type}
                    </span>
                  </td>
                  <td className="px-4 py-2 text-gray-400 font-mono text-xs">{e.target_service}</td>
                  <td className="px-4 py-2 text-gray-400 text-xs">{e.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
