import { useState, useEffect } from 'react'
import { usePolling } from '../hooks/usePolling'

function RateSlider({ label, configKey, value, onChange, min = 0, max = 0.1, step = 0.001 }) {
  return (
    <div className="space-y-1">
      <div className="flex justify-between">
        <label className="text-sm text-gray-300">{label}</label>
        <span className="text-sm font-mono text-blue-400">{parseFloat(value).toFixed(3)}</span>
      </div>
      <input
        type="range"
        min={min} max={max} step={step}
        value={value}
        onChange={e => onChange(configKey, e.target.value)}
        className="w-full accent-blue-500"
      />
    </div>
  )
}

const SCENARIO_BADGE = {
  inactive:  'bg-gray-700 text-gray-400',
  active:    'bg-green-700 text-green-200',
  completed: 'bg-blue-900 text-blue-300',
}

function ScenarioCard({ scenario, onActivate, onDeactivate, activating }) {
  const isActive    = scenario.status === 'active'
  const isCompleted = scenario.status === 'completed'
  const progress    = isActive && scenario.duration_ticks
    ? Math.max(0, Math.round((1 - scenario.ticks_remaining / scenario.duration_ticks) * 100))
    : null

  return (
    <div className={`rounded-lg border p-4 space-y-2 transition-colors ${
      isActive ? 'border-green-600 bg-green-950/20' : 'border-gray-700 bg-gray-750'
    }`}>
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="font-medium text-gray-200 text-sm">{scenario.display_name}</h3>
          <span className={`inline-block mt-1 text-xs px-2 py-0.5 rounded-full font-medium ${SCENARIO_BADGE[scenario.status] ?? SCENARIO_BADGE.inactive}`}>
            {scenario.status}
          </span>
        </div>

        <div className="flex gap-2 shrink-0">
          {!isActive && (
            <button
              onClick={() => onActivate(scenario.id)}
              disabled={activating}
              className="px-3 py-1.5 text-xs rounded bg-green-700 hover:bg-green-600 text-white disabled:opacity-40 transition-colors font-medium"
            >
              {activating ? 'Starting…' : 'Activate'}
            </button>
          )}
          {isActive && (
            <button
              onClick={() => onDeactivate(scenario.id)}
              disabled={activating}
              className="px-3 py-1.5 text-xs rounded bg-red-700 hover:bg-red-600 text-white disabled:opacity-40 transition-colors font-medium"
            >
              {activating ? 'Stopping…' : 'Stop'}
            </button>
          )}
        </div>
      </div>

      <p className="text-gray-500 text-xs leading-relaxed">{scenario.description}</p>

      {/* Progress bar for active scenario */}
      {isActive && progress !== null && (
        <div>
          <div className="flex justify-between text-xs text-gray-500 mb-1">
            <span>{scenario.ticks_remaining} ticks remaining</span>
            <span>{progress}% done</span>
          </div>
          <div className="w-full h-1.5 bg-gray-700 rounded-full">
            <div
              className="h-1.5 bg-green-500 rounded-full transition-all"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      )}

      {/* Rate overrides summary */}
      <div className="flex flex-wrap gap-1.5 pt-1">
        {Object.entries(scenario.config_overrides ?? {}).map(([k, v]) => (
          <span key={k} className="text-[10px] px-1.5 py-0.5 rounded bg-gray-700 text-gray-400 font-mono">
            {k.replace(/_chance$/, '').replace(/_/g, ' ')}: {parseFloat(v).toFixed(3)}
          </span>
        ))}
      </div>
    </div>
  )
}

export default function ConfigPage() {
  const { data: cfg }       = usePolling('/api/config',           5_000)
  const { data: scenarios } = usePolling('/api/config/scenarios', 4_000)

  const [edits, setEdits]     = useState({})
  const [saving, setSaving]   = useState(false)
  const [acting, setActing]   = useState('')
  const [saved, setSaved]     = useState(false)
  const [scenarioActing, setScenarioActing] = useState(false)

  useEffect(() => {
    if (cfg && Object.keys(edits).length === 0) {
      const vals = {}
      Object.entries(cfg).forEach(([k, v]) => { vals[k] = v.value })
      setEdits(vals)
    }
  }, [cfg])

  const set = (key, val) => setEdits(prev => ({ ...prev, [key]: val }))

  const save = async () => {
    setSaving(true)
    setSaved(false)
    const writable = [
      'speed', 'offset_hours', 'day_offset',
      'suspicious_login_chance', 'brute_force_chance',
      'high_utilization_chance', 'exfil_chance',
      'privilege_escalation_chance', 'lateral_movement_chance',
      'slow_brute_force_chance', 'credential_stuffing_chance',
      'inactivity_threshold_hours', 'brute_force_window_minutes',
      'off_hours_start_utc', 'off_hours_end_utc',
    ]
    const updates = {}
    writable.forEach(k => { if (edits[k] !== undefined) updates[k] = String(edits[k]) })
    await fetch('/api/config', {
      method:  'PUT',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ updates }),
    })
    setSaving(false)
    setSaved(true)
    setTimeout(() => setSaved(false), 3000)
  }

  const control = async (action) => {
    setActing(action)
    await fetch(`/api/config/control/${action}`, { method: 'POST' })
    setActing('')
    if (action === 'reset') setEdits({})
  }

  const activateScenario = async (id) => {
    setScenarioActing(true)
    await fetch(`/api/config/scenarios/${id}/activate`, { method: 'POST' })
    setScenarioActing(false)
  }

  const deactivateScenario = async (id) => {
    setScenarioActing(true)
    await fetch(`/api/config/scenarios/${id}/deactivate`, { method: 'POST' })
    setScenarioActing(false)
  }

  const status = cfg?.status?.value ?? '…'

  return (
    <div className="space-y-6 max-w-3xl">
      <h1 className="text-2xl font-bold text-white">Configuration</h1>

      {/* Simulator control */}
      <div className="bg-gray-800 rounded-xl border border-gray-700 p-5 space-y-4">
        <h2 className="font-semibold text-gray-200">Simulator Control</h2>
        <div className="flex items-center gap-3">
          <span className={`w-2.5 h-2.5 rounded-full ${status === 'running' ? 'bg-green-400 animate-pulse' : 'bg-red-500'}`} />
          <span className={`text-sm font-medium ${status === 'running' ? 'text-green-400' : 'text-red-400'}`}>
            {status.toUpperCase()}
          </span>
        </div>
        <div className="flex gap-3">
          <button
            onClick={() => control('start')}
            disabled={acting !== '' || status === 'running'}
            className="px-4 py-2 rounded bg-green-700 hover:bg-green-600 text-white text-sm font-medium disabled:opacity-40 transition-colors"
          >
            {acting === 'start' ? 'Starting…' : 'Start'}
          </button>
          <button
            onClick={() => control('stop')}
            disabled={acting !== '' || status === 'stopped'}
            className="px-4 py-2 rounded bg-red-700 hover:bg-red-600 text-white text-sm font-medium disabled:opacity-40 transition-colors"
          >
            {acting === 'stop' ? 'Stopping…' : 'Stop'}
          </button>
          <button
            onClick={() => control('reset')}
            disabled={acting !== ''}
            className="px-4 py-2 rounded bg-gray-700 hover:bg-gray-600 text-gray-200 text-sm font-medium disabled:opacity-40 transition-colors"
          >
            {acting === 'reset' ? 'Resetting…' : 'Reset Sessions'}
          </button>
        </div>
        <p className="text-gray-600 text-xs">
          Reset clears all in-memory state and restarts the simulator at generation {parseInt(cfg?.generation?.value ?? 1) + 1}.
          Any active scenario is also cancelled.
        </p>
      </div>

      {/* Simulation time */}
      <div className="bg-gray-800 rounded-xl border border-gray-700 p-5 space-y-5">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-gray-200">Simulation Time</h2>
          {/* Live preview of current approx sim date/time */}
          {(() => {
            const offsetH  = parseFloat(edits.offset_hours ?? 0)
            const dayOff   = parseInt(edits.day_offset ?? 0)
            const simNow   = new Date(Date.now() + (offsetH * 3600 + dayOff * 86400) * 1000)
            return (
              <span className="text-xs font-mono text-blue-400 bg-gray-700/60 px-2.5 py-1 rounded">
                sim: {simNow.toLocaleString('en-US', {
                  timeZone: 'UTC',
                  weekday: 'short', month: 'short', day: 'numeric',
                  hour: '2-digit', minute: '2-digit', timeZoneName: 'short',
                })}
              </span>
            )
          })()}
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div className="space-y-1">
            <label className="text-sm text-gray-300">Speed Multiplier</label>
            <input
              type="number" min="0.1" max="100" step="0.1"
              value={edits.speed ?? ''}
              onChange={e => set('speed', e.target.value)}
              className="w-full bg-gray-700 border border-gray-600 rounded px-3 py-2 text-gray-100 text-sm focus:outline-none focus:border-blue-500"
            />
            <p className="text-gray-600 text-xs">1.0 = real time, 10.0 = 10× faster</p>
          </div>
          <div className="space-y-1">
            <label className="text-sm text-gray-300">Time Offset (hours)</label>
            <input
              type="number" min="-23" max="23" step="1"
              value={edits.offset_hours ?? ''}
              onChange={e => set('offset_hours', e.target.value)}
              className="w-full bg-gray-700 border border-gray-600 rounded px-3 py-2 text-gray-100 text-sm focus:outline-none focus:border-blue-500"
            />
            <p className="text-gray-600 text-xs">-10 to simulate 2am when running at noon UTC</p>
          </div>
        </div>

        {/* Day-of-week picker */}
        <div className="space-y-2">
          <label className="text-sm text-gray-300">Day of Week</label>
          {(() => {
            const DAY_LABELS   = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
            const offsetH      = parseFloat(edits.offset_hours ?? 0)
            const dayOff       = parseInt(edits.day_offset ?? 0)
            const simNow       = new Date(Date.now() + (offsetH * 3600 + dayOff * 86400) * 1000)
            // JS getUTCDay(): 0=Sun…6=Sat → convert to 0=Mon…6=Sun
            const simWeekday   = (simNow.getUTCDay() + 6) % 7

            const setDay = (target) => {
              // Shortest path: forward or backward, whichever is ≤3 days away
              const raw   = (target - simWeekday + 7) % 7
              const delta = raw > 3 ? raw - 7 : raw
              set('day_offset', String(dayOff + delta))
            }

            return (
              <div className="flex gap-1.5">
                {DAY_LABELS.map((label, i) => (
                  <button
                    key={label}
                    onClick={() => setDay(i)}
                    className={`flex-1 py-2 rounded text-xs font-medium transition-colors ${
                      i === simWeekday
                        ? 'bg-blue-600 text-white shadow-sm'
                        : i >= 5
                          ? 'bg-gray-700/70 text-gray-500 hover:bg-gray-600 hover:text-gray-300'
                          : 'bg-gray-700 text-gray-400 hover:bg-gray-600 hover:text-gray-200'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            )
          })()}
          <p className="text-gray-600 text-xs">
            Click a day to pin the simulation to that weekday. Weekend buttons are dimmed — activity
            drops sharply on Sat/Sun. Save to apply.
          </p>
        </div>
      </div>

      {/* Anomaly rates */}
      <div className="bg-gray-800 rounded-xl border border-gray-700 p-5 space-y-5">
        <h2 className="font-semibold text-gray-200">Anomaly Injection Rates</h2>
        <p className="text-gray-500 text-xs">
          Active scenarios override these rates automatically.  Changes are picked up within 10 ticks (~20s).
        </p>
        <RateSlider label="Suspicious Login (per user/tick)"    configKey="suspicious_login_chance"    value={edits.suspicious_login_chance    ?? 0.02}  onChange={set} max={0.20} step={0.001} />
        <RateSlider label="Brute Force (per tick)"              configKey="brute_force_chance"          value={edits.brute_force_chance          ?? 0.005} onChange={set} max={0.05} step={0.001} />
        <RateSlider label="Slow Brute Force (per tick)"         configKey="slow_brute_force_chance"     value={edits.slow_brute_force_chance     ?? 0.03}  onChange={set} max={0.20} step={0.005} />
        <RateSlider label="High Utilization (per server/tick)"  configKey="high_utilization_chance"     value={edits.high_utilization_chance     ?? 0.05}  onChange={set} max={0.30} step={0.005} />
        <RateSlider label="Data Exfiltration (per session/tick)"configKey="exfil_chance"                value={edits.exfil_chance                ?? 0.002} onChange={set} max={0.05} step={0.001} />
        <RateSlider label="Privilege Escalation (per tick)"     configKey="privilege_escalation_chance" value={edits.privilege_escalation_chance  ?? 0.003} onChange={set} max={0.05} step={0.001} />
        <RateSlider label="Lateral Movement (per tick)"         configKey="lateral_movement_chance"     value={edits.lateral_movement_chance     ?? 0.002} onChange={set} max={0.05} step={0.001} />
        <RateSlider label="Credential Stuffing (per tick)"     configKey="credential_stuffing_chance"  value={edits.credential_stuffing_chance  ?? 0.002} onChange={set} max={0.05} step={0.001} />
      </div>

      {/* Detection windows */}
      <div className="bg-gray-800 rounded-xl border border-gray-700 p-5 space-y-5">
        <div>
          <h2 className="font-semibold text-gray-200">Detection Windows</h2>
          <p className="text-gray-500 text-xs mt-1">
            Tune detector time windows and thresholds. Changes take effect on the next analytics pass (~30s).
          </p>
        </div>

        <div className="grid grid-cols-2 gap-6">
          {/* Brute force window */}
          <div className="space-y-1">
            <div className="flex justify-between">
              <label className="text-sm text-gray-300">Brute Force Window</label>
              <span className="text-sm font-mono text-blue-400">{edits.brute_force_window_minutes ?? 5} min</span>
            </div>
            <input
              type="range" min="1" max="30" step="1"
              value={edits.brute_force_window_minutes ?? 5}
              onChange={e => set('brute_force_window_minutes', e.target.value)}
              className="w-full accent-blue-500"
            />
            <p className="text-gray-600 text-xs">Time window for detecting rapid login bursts (1–30 min)</p>
          </div>

          {/* Inactivity threshold */}
          <div className="space-y-1">
            <div className="flex justify-between">
              <label className="text-sm text-gray-300">Inactivity Threshold</label>
              <span className="text-sm font-mono text-blue-400">{edits.inactivity_threshold_hours ?? 8}h</span>
            </div>
            <input
              type="range" min="1" max="72" step="1"
              value={edits.inactivity_threshold_hours ?? 8}
              onChange={e => set('inactivity_threshold_hours', e.target.value)}
              className="w-full accent-blue-500"
            />
            <p className="text-gray-600 text-xs">Gap length before an account is considered dormant</p>
          </div>
        </div>

        {/* Off-hours boundary */}
        <div className="space-y-2">
          <label className="text-sm text-gray-300">Off-Hours Window (UTC)</label>
          <div className="flex items-center gap-4">
            <div className="flex-1 space-y-1">
              <div className="flex justify-between text-xs text-gray-500">
                <span>Business hours end</span>
                <span className="font-mono text-blue-400">{String(edits.off_hours_start_utc ?? 21).padStart(2,'0')}:00 UTC</span>
              </div>
              <input
                type="range" min="16" max="23" step="1"
                value={edits.off_hours_start_utc ?? 21}
                onChange={e => set('off_hours_start_utc', e.target.value)}
                className="w-full accent-blue-500"
              />
            </div>
            <div className="flex-1 space-y-1">
              <div className="flex justify-between text-xs text-gray-500">
                <span>Business hours begin</span>
                <span className="font-mono text-blue-400">{String(edits.off_hours_end_utc ?? 7).padStart(2,'0')}:00 UTC</span>
              </div>
              <input
                type="range" min="4" max="10" step="1"
                value={edits.off_hours_end_utc ?? 7}
                onChange={e => set('off_hours_end_utc', e.target.value)}
                className="w-full accent-blue-500"
              />
            </div>
          </div>
          <p className="text-gray-600 text-xs">
            Logins outside this window are flagged as off-hours.
            Currently: before {String(edits.off_hours_end_utc ?? 7).padStart(2,'0')}:00 or after {String(edits.off_hours_start_utc ?? 21).padStart(2,'0')}:00 UTC.
          </p>
        </div>
      </div>

      {/* Save button */}
      <div className="flex items-center gap-4">
        <button
          onClick={save}
          disabled={saving}
          className="px-6 py-2.5 rounded bg-blue-600 hover:bg-blue-500 text-white font-medium text-sm disabled:opacity-50 transition-colors"
        >
          {saving ? 'Saving…' : 'Save Changes'}
        </button>
        {saved && <span className="text-green-400 text-sm">✓ Saved — simulator picks up changes within 10 ticks</span>}
      </div>

      {/* Scenarios */}
      <div className="bg-gray-800 rounded-xl border border-gray-700 p-5 space-y-4">
        <div>
          <h2 className="font-semibold text-gray-200">Attack Scenarios</h2>
          <p className="text-gray-500 text-xs mt-1">
            Activate a scenario to inject elevated anomaly conditions for a fixed number of ticks.
            Rates automatically restore when the scenario completes or when you click Stop.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-3">
          {(scenarios ?? []).map(s => (
            <ScenarioCard
              key={s.id}
              scenario={s}
              onActivate={activateScenario}
              onDeactivate={deactivateScenario}
              activating={scenarioActing}
            />
          ))}
          {!scenarios?.length && (
            <p className="text-gray-600 text-sm">No scenarios found — run seed.py to populate.</p>
          )}
        </div>
      </div>
    </div>
  )
}
