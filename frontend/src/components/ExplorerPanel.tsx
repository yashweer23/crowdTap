import { useEffect, useState } from 'react'
import { loadExplorer } from '../services/api'
import type { ExplorerResult } from '../types/api'
import { ErrorNotice } from './ErrorNotice'
import { ExplorerChart } from './ExplorerChart'

function number(value: number | null) {
  return value === null ? 'Unavailable' : value.toLocaleString(undefined, { maximumFractionDigits: 2 })
}
function signed(value: number | null) {
  return value === null ? 'Unavailable' : `${value > 0 ? '+' : ''}${number(value)}`
}

export function ExplorerPanel({ snapshotId, contentHash }: { snapshotId: string; contentHash: string }) {
  const [result, setResult] = useState<ExplorerResult | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    const controller = new AbortController()
    setResult(null)
    setFailure(null)
    setLoading(true)
    loadExplorer(snapshotId, controller.signal).then(value => {
      if (!active) return
      if (value.snapshot_id !== snapshotId || value.content_hash !== contentHash) {
        throw new Error('Analytics do not match this saved snapshot. Please retry.')
      }
      setResult(value)
    }).catch((error: unknown) => {
      if (active) setFailure(error instanceof Error ? error.message : 'Explorer analytics could not be loaded.')
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false; controller.abort() }
  }, [snapshotId, contentHash, attempt])
  const metrics = result?.metrics
  const unavailable = metrics?.availability_reason?.message
  return (
    <section className="mt-6 border-y border-slate-200 py-6" aria-labelledby="explorer-analytics-title">
      <h3 id="explorer-analytics-title" className="text-lg font-semibold">Descriptive overview</h3>
      {loading && <p role="status" className="mt-3 text-sm text-slate-600">Calculating from the saved snapshot…</p>}
      {failure && <ErrorNotice message={failure} onRetry={() => setAttempt(value => value + 1)} />}
      {result && metrics && <>
        <dl className="mt-4 grid gap-x-6 gap-y-5 sm:grid-cols-2 xl:grid-cols-3">
          {[
            ['Observed pageviews', metrics.total_observed_views, 'Sum of observed days; missing days are excluded.'],
            ['Average daily views', metrics.mean_observed_daily_views, `Mean across ${metrics.observed_days} observed days.`],
            ['Median daily views', metrics.median_observed_daily_views, 'Middle observed daily count.'],
            ['Peak observed views', metrics.peak_views, metrics.peak_date ? `${metrics.peak_date}${(metrics.tied_peak_count ?? 0) > 1 ? ` · earliest of ${metrics.tied_peak_count} tied days` : ''}` : 'No observed peak date.'],
            ['Daily variability', metrics.daily_variability, 'Population standard deviation of observed daily counts; measured in pageviews.'],
          ].map(([label, value, explanation]) => <div key={String(label)}>
            <dt className="text-sm text-slate-500">{label}</dt>
            <dd className="mt-1 text-xl font-semibold tabular-nums">{number(value as number | null)}</dd>
            <dd className="mt-1 text-xs leading-5 text-slate-500">{value === null ? unavailable : explanation}</dd>
          </div>)}
        </dl>
        {result.quality.status !== 'complete' && <p className="mt-4 text-sm leading-6 text-amber-900">These summaries cover {metrics.observed_days} of {metrics.requested_days} requested days. Totals exclude missing dates; peaks describe observed days only.</p>}
        {result.quality.freshness === 'stale' && <p className="mt-3 text-sm text-amber-900">This snapshot contains stale observations. Complete date coverage does not establish freshness.</p>}
        <div className="mt-6 grid gap-5 border-t border-slate-200 pt-5 md:grid-cols-2">
          {result.growth.map(growth => <div key={growth.window_days}>
            <h4 className="text-sm font-medium">{growth.window_days}-day growth</h4>
            <p className="mt-1 text-xl font-semibold tabular-nums">{growth.percentage_change === null ? 'Unavailable' : `${signed(growth.percentage_change)}%`}</p>
            {growth.reason && <p className="mt-2 text-xs leading-5 text-slate-500">{growth.reason.message}</p>}
            {growth.available && <p className="mt-2 text-sm text-slate-600">Absolute change: {signed(growth.absolute_change)} pageviews<br />{number(growth.previous_total)} → {number(growth.current_total)} pageviews</p>}
            <p className="mt-2 text-xs leading-5 text-slate-500">Current: {growth.current_range.start} to {growth.current_range.end}<br />Previous: {growth.previous_range.start} to {growth.previous_range.end}</p>
          </div>)}
        </div>
        {metrics.observed_days === 0
          ? <p className="mt-6 rounded-md bg-slate-50 p-4 text-sm text-slate-600">This snapshot has no observed pageviews. Metrics and plotted lines are unavailable. Choose another date range to prepare a new dataset; missing values have not been replaced with zero.</p>
          : <ExplorerChart key={snapshotId} result={result} />}
        <p className="mt-4 text-xs text-slate-500">Method: {result.analytics_version}. These are descriptive measurements, not a trend classification or forecast.</p>
      </>}
    </section>
  )
}
