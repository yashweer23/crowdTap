import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { ErrorNotice } from './ErrorNotice'
import { createDataset, loadPageviews } from '../services/api'
import type { DateRange, PageviewsResponse } from '../types/api'

function iso(day: Date) { return day.toISOString().slice(0, 10) }
function validDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const parsed = new Date(`${value}T00:00:00Z`)
  return Number.isFinite(parsed.getTime()) && iso(parsed) === value
}
function describeRanges(ranges: DateRange[]) {
  const text = ranges.slice(0, 5).map(range => range.start === range.end ? range.start : `${range.start} to ${range.end}`).join('; ')
  return text + (ranges.length > 5 ? `; and ${ranges.length - 5} more ranges` : '')
}

export function PageviewPanel({ topicId }: { topicId: string }) {
  const [params, setParams] = useSearchParams()
  const requestedStart = params.get('start')
  const requestedEnd = params.get('end')
  const [defaults] = useState(() => {
    const end = new Date()
    end.setUTCHours(0, 0, 0, 0)
    end.setUTCDate(end.getUTCDate() - 1)
    const start = new Date(end)
    start.setUTCDate(start.getUTCDate() - 29)
    return { start: iso(start), end: iso(end) }
  })
  const [start, setStart] = useState(requestedStart ?? defaults.start)
  const [end, setEnd] = useState(requestedEnd ?? defaults.end)
  const [data, setData] = useState<PageviewsResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const active = useRef(0)
  const [preparing, setPreparing] = useState(false)
  const [prepareFailure, setPrepareFailure] = useState<string | null>(null)
  const preparation = useRef<{ id: number; controller?: AbortController }>({ id: 0 })

  useEffect(() => {
    setPreparing(false)
    setPrepareFailure(null)
    return () => { preparation.current.id += 1; preparation.current.controller?.abort() }
  }, [topicId, start, end])

  function editDate(value: string, field: 'start' | 'end') {
    preparation.current.id += 1
    preparation.current.controller?.abort()
    setPreparing(false)
    setPrepareFailure(null)
    if (field === 'start') setStart(value)
    else setEnd(value)
  }

  async function prepare() {
    const invalid = validate(start, end)
    if (invalid) { setPrepareFailure(invalid); return }
    preparation.current.controller?.abort()
    const controller = new AbortController()
    const id = ++preparation.current.id
    preparation.current.controller = controller
    setPrepareFailure(null)
    setPreparing(true)
    try {
      const snapshot = await createDataset(topicId, start, end, controller.signal)
      if (id !== preparation.current.id) return
      setParams({ topic: snapshot.payload.source.topic_id, start: snapshot.payload.requested_range.start,
        end: snapshot.payload.requested_range.end, dataset: snapshot.id })
    } catch (error) {
      if (id === preparation.current.id) setPrepareFailure(error instanceof Error ? error.message : 'Dataset preparation failed. Please retry.')
    } finally {
      if (id === preparation.current.id) setPreparing(false)
    }
  }

  function validate(first: string, last: string) {
    if (!validDate(first) || !validDate(last)) return 'Enter valid start and end dates in YYYY-MM-DD format.'
    if (first > last) return 'Start date must not be after end date.'
    if (first < '2015-07-01' || last > defaults.end) return `Choose dates from 2015-07-01 through ${defaults.end} (yesterday UTC).`
    return null
  }

  useEffect(() => {
    const id = ++active.current
    const controller = new AbortController()
    setStart(requestedStart ?? defaults.start)
    setEnd(requestedEnd ?? defaults.end)
    setData(null)
    setFailure(null)
    setLoading(false)
    if (requestedStart !== null || requestedEnd !== null) {
      const invalid = validate(requestedStart ?? '', requestedEnd ?? '')
      if (invalid) setFailure(invalid)
      else {
        setLoading(true)
        loadPageviews(topicId, requestedStart!, requestedEnd!, controller.signal).then(result => {
          if (active.current === id) setData(result)
        }).catch((error: unknown) => {
          if (active.current === id) setFailure(error instanceof Error ? error.message : 'Pageview retrieval failed. Please retry.')
        }).finally(() => { if (active.current === id) setLoading(false) })
      }
    }
    return () => { active.current += 1; controller.abort() }
  }, [topicId, requestedStart, requestedEnd, attempt, defaults])

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const invalid = validate(start, end)
    if (invalid) { setFailure(invalid); return }
    setParams(previous => {
      const next = new URLSearchParams(previous)
      next.set('start', start)
      next.set('end', end)
      return next
    })
    setAttempt(value => value + 1)
  }

  return (
    <section className="mt-6 border-t border-slate-200 pt-6" aria-labelledby="pageviews-title">
      <h3 id="pageviews-title" className="text-lg font-semibold">Historical pageviews</h3>
      <p className="mt-2 text-sm leading-6 text-slate-600">Retrieve daily user pageviews across all access methods. Dates are inclusive UTC calendar days. Yesterday’s data may not yet be published.</p>
      <form onSubmit={submit} className="mt-4 flex flex-wrap items-end gap-4">
        <div className="min-w-0 flex-1 basis-44">
          <label htmlFor="pageviews-start" className="block text-sm font-medium">Start date</label>
          <input id="pageviews-start" type="date" required min="2015-07-01" max={defaults.end} value={start} onChange={event => editDate(event.target.value, 'start')} className="mt-2 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" />
        </div>
        <div className="min-w-0 flex-1 basis-44">
          <label htmlFor="pageviews-end" className="block text-sm font-medium">End date</label>
          <input id="pageviews-end" type="date" required min="2015-07-01" max={defaults.end} value={end} onChange={event => editDate(event.target.value, 'end')} className="mt-2 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" />
        </div>
        <button type="submit" disabled={loading || preparing} className="button-primary">{loading ? 'Loading…' : 'Load pageviews'}</button>
        <button type="button" disabled={loading || preparing} onClick={() => void prepare()} className="button-secondary">{preparing ? 'Preparing…' : 'Prepare dataset'}</button>
      </form>
      <p className="mt-3 text-xs leading-5 text-slate-500">The server enforces the configured range limit (366 days by default). Title changes and separately counted redirects can affect coverage; previous titles and redirects are not combined.</p>
      <div role="status" aria-live="polite" aria-atomic="true" className="mt-4 text-sm text-slate-600">
        {loading && 'Checking the cache and retrieving required date ranges…'}
        {preparing && 'Preparing and saving a dataset from this date range…'}
        {data && !loading && `${data.observation_count} of ${data.requested_days} daily observations available. Result: ${data.status}. Freshness: ${data.freshness}.`}
      </div>
      {failure && <ErrorNotice message={failure} onRetry={requestedStart && requestedEnd ? () => setAttempt(value => value + 1) : undefined} />}
      {prepareFailure && <ErrorNotice message={prepareFailure} onRetry={() => void prepare()} />}
      {data && (
        <div className="mt-5">
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
            <div><dt className="text-slate-500">Requested dates (UTC)</dt><dd className="mt-1">{data.requested_range.start} to {data.requested_range.end}</dd></div>
            <div><dt className="text-slate-500">Coverage / freshness</dt><dd className="mt-1 capitalize">{data.coverage} / {data.freshness}</dd></div>
            <div><dt className="text-slate-500">Observation source</dt><dd className="mt-1">{data.origin === 'both' ? 'Cache and Wikimedia' : data.origin === 'upstream' ? 'Wikimedia' : data.origin === 'cache' ? 'Cache' : 'No observations'}</dd></div>
            <div><dt className="text-slate-500">Retrieval</dt><dd className="mt-1">{data.retrieval.cache_observations} cached · {data.retrieval.upstream_observations} retrieved · {data.retrieval.upstream_requests} upstream requests</dd></div>
          </dl>
          <p className="mt-4 text-sm">Source article: <a className="text-teal-800 underline underline-offset-4" href={data.source.article_url} target="_blank" rel="noopener noreferrer">{data.source.source_title}<span className="sr-only"> (opens in a new tab)</span></a></p>
          <p className="mt-1 text-xs text-slate-500">{data.source.project} · {data.source.access} · {data.source.agent} · {data.source.granularity}</p>
          {data.warnings.filter(warning => warning.code !== 'title_history').map((warning, index) => (
            <div key={`${warning.code}-${index}`} className="mt-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
              <p>{warning.message}</p>
              {warning.ranges.length > 0 && <p className="mt-1 text-xs">{describeRanges(warning.ranges)}</p>}
            </div>
          ))}
          {data.missing_ranges.length > 0 && <p className="mt-4 text-sm text-slate-600">Missing dates: {describeRanges(data.missing_ranges)}. Missing values are not zero.</p>}
          {data.retrieval.next_retry_at && <p className="mt-3 text-xs text-slate-500">Next retry eligible from {new Date(data.retrieval.next_retry_at).toISOString().replace('T', ' ')} (UTC). No background refresh runs.</p>}
          {data.observation_count === 0 ? <p className="mt-5 text-sm text-slate-600">No observations are available for this range. Try another range or retry after the unavailable-data interval.</p> : (
            <div className="mt-6 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <caption className="mb-3 text-left text-sm font-medium">Observation preview — first {Math.min(10, data.observation_count)} of {data.observation_count} available days</caption>
                <thead className="border-b border-slate-200 text-slate-600"><tr><th scope="col" className="py-2 pr-4">Date (UTC)</th><th scope="col" className="py-2 pr-4">Pageviews</th><th scope="col" className="py-2">Freshness</th></tr></thead>
                <tbody>{data.observations.slice(0, 10).map(item => <tr key={item.date} className="border-b border-slate-100"><th scope="row" className="py-2 pr-4 font-normal whitespace-nowrap">{item.date}</th><td className="py-2 pr-4 tabular-nums">{item.views.toLocaleString()}</td><td className="py-2">{item.stale ? 'Stale cached value' : 'Fresh'}</td></tr>)}</tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
