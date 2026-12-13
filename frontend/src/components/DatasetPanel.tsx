import { SaveReport } from './SaveReport'
import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, loadDataset } from '../services/api'
import type { DatasetSnapshot, DateRange } from '../types/api'
import { ExplorerPanel } from './ExplorerPanel'
import { ErrorNotice } from './ErrorNotice'

function compactRanges(ranges: DateRange[]) {
  return ranges.slice(0, 4).map(range => range.start === range.end ? range.start : `${range.start} to ${range.end}`).join('; ')
    + (ranges.length > 4 ? `; and ${ranges.length - 4} more ranges` : '')
}

export function DatasetPanel({ datasetId }: { datasetId: string }) {
  const [params, setParams] = useSearchParams()
  const routeTopic = params.get('topic')
  const routeStart = params.get('start')
  const routeEnd = params.get('end')
  const [snapshot, setSnapshot] = useState<DatasetSnapshot | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [attempt, setAttempt] = useState(0)
  const heading = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    let active = true
    const controller = new AbortController()
    setSnapshot(null)
    setFailure(null)
    setLoading(true)
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(datasetId)) {
      setFailure('This dataset link is invalid. Choose a topic to start again.')
      setLoading(false)
    } else {
      loadDataset(datasetId, controller.signal).then(value => {
        if (active) setSnapshot(value)
      }).catch((error: unknown) => {
        if (!active) return
        setFailure(error instanceof ApiError && error.status === 404 ? 'This dataset could not be found.'
          : error instanceof Error ? error.message : 'The saved dataset could not be loaded.')
      }).finally(() => { if (active) setLoading(false) })
    }
    return () => { active = false; controller.abort() }
  }, [datasetId, attempt])
  useEffect(() => { if (snapshot) heading.current?.focus() }, [snapshot])

  const data = snapshot?.payload
  const mismatch = data && ((routeTopic !== null && routeTopic !== data.source.topic_id)
    || (routeStart !== null && routeStart !== data.requested_range.start)
    || (routeEnd !== null && routeEnd !== data.requested_range.end))

  function leaveSnapshot(start?: string, end?: string) {
    if (!data) { setParams({}); return }
    setParams({ topic: data.source.topic_id, start: start ?? data.requested_range.start, end: end ?? data.requested_range.end })
  }

  return (
    <section className="mt-8" aria-labelledby="dataset-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="dataset-title" ref={heading} tabIndex={-1} className="text-xl font-semibold">Saved dataset</h2>
        <button className="button-secondary" onClick={() => setParams({})}>Change topic</button>
      </div>
      <p role="status" aria-live="polite" className="mt-3 text-sm text-slate-600">{loading ? 'Loading the saved dataset…' : ''}</p>
      {failure && <ErrorNotice message={failure} onRetry={() => setAttempt(value => value + 1)} />}
      {mismatch && <ErrorNotice message="The topic or dates in this link do not match the saved dataset. Open the snapshot with its recorded topic and dates." onRetry={() => setParams({ topic: data.source.topic_id, start: data.requested_range.start, end: data.requested_range.end, dataset: datasetId }, { replace: true })} />}
      {snapshot && data && !mismatch && (
        <div className="mt-4 rounded-lg border border-slate-200 bg-white p-6">
          <p className="eyebrow">Captured topic</p>
          <h3 className="mt-2 text-2xl font-semibold tracking-tight">{data.source.source_title}</h3>
          <p className="mt-3 text-sm leading-6 text-slate-600">{data.source.description || 'No description was available at capture.'}</p>
          <a className="mt-3 inline-block text-sm text-teal-800 underline underline-offset-4" href={data.source.article_url} target="_blank" rel="noopener noreferrer">Read source article on Wikipedia<span className="sr-only"> (opens in a new tab)</span></a>
          <p className="mt-2 text-xs text-slate-500">{data.source.project} · {data.source.access} · {data.source.agent} · {data.source.granularity}</p>
          <p className="mt-4 text-sm text-slate-600">This saved view stays unchanged when the live cache updates. Freshness and article metadata below describe the time of capture.</p>
          <div className="mt-5 flex flex-wrap items-end gap-4">
            <label className="min-w-0 flex-1 basis-44 text-sm font-medium">Start date
              <input type="date" value={data.requested_range.start} onChange={event => leaveSnapshot(event.target.value, undefined)} className="mt-2 block w-full rounded-md border border-slate-300 px-3 py-2" />
            </label>
            <label className="min-w-0 flex-1 basis-44 text-sm font-medium">End date
              <input type="date" value={data.requested_range.end} onChange={event => leaveSnapshot(undefined, event.target.value)} className="mt-2 block w-full rounded-md border border-slate-300 px-3 py-2" />
            </label>
            <button className="button-secondary" onClick={() => leaveSnapshot()}>Return to live data</button>
          </div>
          <p className="mt-2 text-xs text-slate-500">Changing dates leaves this snapshot. The saved dataset itself is unchanged.</p>
          <Link className="button-secondary mt-5 inline-flex" to={`/anomaly-detection?dataset=${snapshot.id}&view=spikes-and-drops`}>View anomalies</Link>
          <Link className="button-secondary mt-5 ml-2 inline-flex" to={`/forecasting?dataset=${snapshot.id}&horizon=30`}>View forecasting</Link>
          <Link className="button-secondary mt-5 ml-2 inline-flex" to={`/trend-lifecycle?dataset=${snapshot.id}`}>View lifecycle</Link>
          <Link className="button-secondary mt-5 ml-2 inline-flex" to={`/similarity?dataset=${snapshot.id}`}>Find similar patterns</Link>
          <SaveReport key={snapshot.id} ids={[snapshot.id]} articles={[data.source.source_title]} dates={data.requested_range} />
          <ExplorerPanel key={snapshot.id} snapshotId={snapshot.id} contentHash={snapshot.content_hash} />
          <dl className="mt-6 grid gap-4 text-sm sm:grid-cols-2">
            <div><dt className="text-slate-500">Coverage</dt><dd className="mt-1 capitalize">{data.quality.status} · {data.quality.coverage_percentage}%</dd></div>
            <div><dt className="text-slate-500">Daily observations</dt><dd className="mt-1">{data.quality.observed_count} observed / {data.quality.expected_count} expected · {data.quality.missing_count} missing</dd></div>
            <div><dt className="text-slate-500">Freshness at capture</dt><dd className="mt-1 capitalize">{data.quality.freshness}</dd></div>
            <div><dt className="text-slate-500">Retrieval status at capture</dt><dd className="mt-1 capitalize">{data.quality.retrieval_status}</dd></div>
            <div><dt className="text-slate-500">First / last observed date</dt><dd className="mt-1">{data.quality.first_observed_date ?? 'None'} / {data.quality.last_observed_date ?? 'None'}</dd></div>
            <div><dt className="text-slate-500">Longest uninterrupted coverage</dt><dd className="mt-1">{data.quality.longest_observed_segment
              ? `${data.quality.longest_observed_segment.count} days (${data.quality.longest_observed_segment.start} to ${data.quality.longest_observed_segment.end})` : 'No observed segment'}</dd></div>
          </dl>
          <p className="mt-3 text-xs text-slate-500">Coverage uses every UTC day in the inclusive requested range as its denominator.</p>
          {data.quality.missing_ranges.length > 0 && <p className="mt-4 text-sm text-slate-600">Missing ranges: {compactRanges(data.quality.missing_ranges)}</p>}
          <div className="mt-5 border-t border-slate-200 pt-4 text-sm text-slate-600">
            <p>Observation preview: {data.readiness.observation_preview.available ? 'available' : 'no observed values'}.</p>
            <p className="mt-1">Complete daily series: {data.readiness.complete_daily_series.available ? 'available' : 'not available — gaps remain'}.</p>
            {data.readiness.limitations.map(item => <p className="mt-2" key={item.code}>{item.message}</p>)}
            <p className="mt-2 text-xs text-slate-500">{data.readiness.scope}</p>
          </div>
          {data.warnings.map((warning, index) => <div key={`${warning.code}-${index}`} className="mt-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950"><p>{warning.message}</p>{warning.ranges.length > 0 && <p className="mt-1 text-xs">{compactRanges(warning.ranges)}</p>}</div>)}
          <div className="mt-6 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <caption className="mb-3 text-left font-medium">Dataset preview — first {Math.min(10, data.observations.length)} of {data.observations.length} calendar days</caption>
              <thead className="border-b border-slate-200 text-slate-600"><tr><th scope="col" className="py-2 pr-4">Date (UTC)</th><th scope="col" className="py-2 pr-4">Pageviews</th><th scope="col" className="py-2">Observation</th></tr></thead>
              <tbody>{data.observations.slice(0, 10).map(row => <tr key={row.date} className="border-b border-slate-100"><th scope="row" className="py-2 pr-4 font-normal whitespace-nowrap">{row.date}</th><td className="py-2 pr-4 tabular-nums">{row.missing ? 'Missing' : row.views?.toLocaleString()}</td><td className="py-2">{row.missing ? 'Not returned' : 'Observed'}</td></tr>)}</tbody>
            </table>
          </div>
          <details className="mt-6 border-t border-slate-200 pt-4 text-xs text-slate-500">
          <summary className="cursor-pointer font-medium">Snapshot details</summary>
          <dl className="mt-3 space-y-2">
            <div><dt className="inline">Snapshot ID: </dt><dd className="inline break-all">{snapshot.id}</dd></div>
            <div><dt className="inline">Content hash: </dt><dd className="inline" title={snapshot.content_hash}>{snapshot.content_hash.slice(0, 16)}…</dd></div>
            <div><dt className="inline">Captured (UTC): </dt><dd className="inline">{new Date(snapshot.created_at).toISOString().replace('T', ' ')}</dd></div>
            <div><dt className="inline">Preparation policy: </dt><dd className="inline">{snapshot.policy_version}</dd></div>
          </dl>
          </details>
        </div>
      )}
    </section>
  )
}
