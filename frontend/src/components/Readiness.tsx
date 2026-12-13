import { useEffect, useState } from 'react'
import { getReadiness } from '../services/api'
import type { ReadinessState } from '../types/api'

export function Readiness() {
  const [status, setStatus] = useState<ReadinessState>({ state: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    // Slightly longer than the maximum configurable backend readiness deadline.
    const timer = window.setTimeout(() => controller.abort(), 35_000)
    setStatus({ state: 'loading' })
    getReadiness(controller.signal)
      .then(() => { if (active) setStatus({ state: 'ready' }) })
      .catch((error: unknown) => {
        if (!active) return
        const message = controller.signal.aborted
          ? 'The readiness check timed out.'
          : error instanceof Error ? error.message : 'The API could not be reached.'
        setStatus({ state: 'unavailable', message })
      })
      .finally(() => window.clearTimeout(timer))
    return () => { active = false; window.clearTimeout(timer); controller.abort() }
  }, [attempt])

  return (
    <section className="status-panel" aria-labelledby="system-title">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="eyebrow">Live connection</p>
          <h2 id="system-title" className="mt-2 text-lg font-semibold">Application readiness</h2>
        </div>
        <button className="button-secondary" onClick={() => setAttempt(value => value + 1)} disabled={status.state === 'loading'}>
          {status.state === 'loading' ? 'Checking…' : 'Check again'}
        </button>
      </div>
      <div role="status" aria-live="polite" aria-atomic="true" className="mt-6">
        <p className="flex items-center gap-2.5 font-medium">
          <span aria-hidden="true" className={`status-dot ${status.state}`} />
          {status.state === 'loading' ? 'Checking backend readiness' : status.state === 'ready' ? 'Backend ready' : 'Backend unavailable'}
        </p>
        <p className="mt-2 text-sm text-slate-600">
          {status.state === 'loading' ? 'Waiting for the API and database connectivity check.'
            : status.state === 'ready' ? 'The API responded and PostgreSQL is connected.'
            : `${status.message} Check that the backend and database are running, then try again.`}
        </p>
      </div>
      <p className="mt-6 border-t border-slate-200 pt-4 text-xs text-slate-500">Checks API and database connectivity only, not Wikimedia data availability.</p>
    </section>
  )
}
