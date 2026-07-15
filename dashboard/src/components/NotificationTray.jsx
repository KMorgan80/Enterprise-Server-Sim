import { useState, useEffect, useRef } from 'react'

const SEV_COLORS = {
  critical: 'border-red-500 bg-red-950',
  high:     'border-orange-500 bg-orange-950',
}

const SEV_BADGE = {
  critical: 'bg-red-600',
  high:     'bg-orange-500',
}

export default function NotificationTray() {
  const [alerts, setAlerts]       = useState([])
  const [dismissed, setDismissed] = useState(new Set())
  const seenIds                   = useRef(new Set())

  useEffect(() => {
    const poll = async () => {
      try {
        const res  = await fetch('/api/anomalies?resolved=false&limit=50')
        const data = await res.json()
        const fresh = data.filter(
          f => ['critical', 'high'].includes(f.severity) &&
               !seenIds.current.has(f.id)
        )
        if (fresh.length) {
          fresh.forEach(f => seenIds.current.add(f.id))
          setAlerts(prev => [...fresh, ...prev].slice(0, 10))
        }
      } catch (_) {}
    }
    poll()
    const id = setInterval(poll, 10_000)
    return () => clearInterval(id)
  }, [])

  const visible = alerts.filter(a => !dismissed.has(a.id))
  if (!visible.length) return null

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 w-80">
      {visible.map(alert => (
        <div
          key={alert.id}
          className={`relative border rounded-lg p-3 text-sm shadow-xl ${SEV_COLORS[alert.severity] ?? 'border-gray-600 bg-gray-800'}`}
        >
          <div className="flex items-start gap-2">
            <span className={`mt-0.5 shrink-0 text-xs font-bold uppercase px-1.5 py-0.5 rounded ${SEV_BADGE[alert.severity] ?? 'bg-gray-600'} text-white`}>
              {alert.severity}
            </span>
            <p className="text-gray-200 leading-snug flex-1">
              {alert.description}
            </p>
          </div>
          <p className="text-gray-500 text-xs mt-1">
            {new Date(alert.detected_at).toLocaleTimeString()}
          </p>
          <button
            onClick={() => setDismissed(prev => new Set([...prev, alert.id]))}
            className="absolute top-2 right-2 text-gray-500 hover:text-gray-200 text-lg leading-none"
            aria-label="dismiss"
          >
            ×
          </button>
        </div>
      ))}
    </div>
  )
}
