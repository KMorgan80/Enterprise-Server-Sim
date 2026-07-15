/**
 * LiveFeed — real-time event stream via SSE.
 *
 * Connects to /api/stream using the browser's EventSource API and maintains
 * a rolling buffer of the 50 most recent events.  Each event type is rendered
 * with its own colour and icon so different activity categories are visually
 * distinct at a glance.
 *
 * The component auto-reconnects if the SSE connection drops (EventSource
 * handles this natively with exponential back-off).
 */
import { useEffect, useRef, useState } from 'react'

const MAX_EVENTS = 50

// Colour and label per event type discriminator.
const TYPE_CONFIG = {
  login: {
    label:  'Login',
    color:  (e) => e.success ? 'text-green-400' : 'text-red-400',
    dot:    (e) => e.success ? 'bg-green-400'   : 'bg-red-500',
    text:   (e) => e.success
      ? `${e.username} logged in from ${e.city}`
      : `${e.username} — failed login from ${e.city} (${e.failure_reason})`,
  },
  user_event: {
    label: 'Activity',
    color: () => 'text-blue-300',
    dot:   () => 'bg-blue-400',
    text:  (e) => `${e.username} · ${e.event_type.replace(/_/g, ' ')} → ${e.resource}`,
  },
  dev_event: {
    label: 'Dev',
    color: () => 'text-purple-300',
    dot:   () => 'bg-purple-400',
    text:  (e) => `${e.name} (${e.team}) · ${e.event_type} on ${e.target_service}`,
  },
  health: {
    label: 'Health',
    color: (e) => ({
      critical:  'text-red-400',
      warning:   'text-yellow-400',
      recovered: 'text-blue-400',
      healthy:   'text-green-400',
    }[e.status] ?? 'text-gray-400'),
    dot: (e) => ({
      critical:  'bg-red-500 animate-pulse',
      warning:   'bg-yellow-400',
      recovered: 'bg-blue-400',
      healthy:   'bg-green-400',
    }[e.status] ?? 'bg-gray-400'),
    text: (e) => `${e.server_name} → ${e.status}${e.triggered_by ? ` (${e.triggered_by})` : ''}`,
  },
  incident: {
    label: 'Incident',
    color: (e) => e.severity === 'critical' ? 'text-red-400' : 'text-orange-400',
    dot:   (e) => e.severity === 'critical' ? 'bg-red-500 animate-pulse' : 'bg-orange-400',
    text:  (e) => `INCIDENT: ${e.server_name} is ${e.severity}${e.triggered_by ? ` — ${e.triggered_by}` : ''}`,
  },
}

function FeedRow({ event }) {
  const cfg  = TYPE_CONFIG[event.type]
  if (!cfg) return null

  const time = new Date(event.time).toLocaleTimeString([], {
    hour:   '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })

  return (
    <div className="flex items-start gap-2 px-3 py-2 border-b border-gray-700/40 hover:bg-gray-700/20 text-xs">
      {/* Status dot */}
      <span className={`mt-1 w-1.5 h-1.5 rounded-full shrink-0 ${cfg.dot(event)}`} />

      {/* Timestamp */}
      <span className="font-mono text-gray-600 shrink-0 w-16">{time}</span>

      {/* Type badge */}
      <span className="shrink-0 px-1.5 py-0.5 rounded text-gray-400 bg-gray-700 uppercase tracking-wide text-[10px]">
        {cfg.label}
      </span>

      {/* Description */}
      <span className={`flex-1 min-w-0 truncate ${cfg.color(event)}`}>
        {cfg.text(event)}
      </span>
    </div>
  )
}

export default function LiveFeed({ maxEvents = MAX_EVENTS }) {
  const [events, setEvents]       = useState([])
  const [connected, setConnected] = useState(false)
  const sourceRef                 = useRef(null)

  useEffect(() => {
    const es = new EventSource('/api/stream')
    sourceRef.current = es

    es.onopen = () => setConnected(true)
    es.onerror = () => setConnected(false)

    es.onmessage = (msg) => {
      try {
        const event = JSON.parse(msg.data)
        setEvents(prev => {
          const next = [event, ...prev]
          return next.length > maxEvents ? next.slice(0, maxEvents) : next
        })
      } catch {
        // Ignore malformed frames.
      }
    }

    return () => {
      es.close()
      setConnected(false)
    }
  }, [maxEvents])

  return (
    <div className="bg-gray-800 rounded-xl border border-gray-700 flex flex-col h-full">
      {/* Header */}
      <div className="px-4 py-3 border-b border-gray-700 flex items-center justify-between">
        <h2 className="font-semibold text-gray-200 text-sm">Live Feed</h2>
        <div className="flex items-center gap-1.5">
          <span className={`w-2 h-2 rounded-full ${connected ? 'bg-green-400 animate-pulse' : 'bg-gray-500'}`} />
          <span className={`text-xs ${connected ? 'text-green-400' : 'text-gray-500'}`}>
            {connected ? 'live' : 'connecting…'}
          </span>
        </div>
      </div>

      {/* Event list */}
      <div className="flex-1 overflow-auto">
        {events.length === 0 ? (
          <div className="flex items-center justify-center h-32 text-gray-600 text-xs">
            Waiting for events…
          </div>
        ) : (
          events.map((e, i) => <FeedRow key={i} event={e} />)
        )}
      </div>

      {/* Footer */}
      <div className="px-3 py-1.5 border-t border-gray-700/50 text-right">
        <span className="text-gray-600 text-[10px]">showing last {events.length} events</span>
      </div>
    </div>
  )
}
