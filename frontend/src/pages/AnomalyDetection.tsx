import { SaveReport } from '../components/SaveReport'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import type { Data } from 'plotly.js'
import { ChangePoints } from '../components/ChangePoints'
import { ErrorNotice } from '../components/ErrorNotice'
import { LineChart } from '../components/LineChart'
import { loadAnomalies, loadChangePoints } from '../services/api'
import type { AnomalyDay, AnomalyEvent, AnomalyResult } from '../types/api'

const format = (value: number | null) => value === null ? 'Unavailable' : value.toLocaleString(undefined, {maximumFractionDigits: 2})
const signed = (value: number) => (value > 0 ? '+' : '') + format(value)
const cell = 'border-b border-slate-200 px-3 py-2 text-left'

export function AnomalyDetection() {
  const [params] = useSearchParams()
  const id = params.get('dataset')
  return <>
    <p className="eyebrow">Saved dataset analysis</p>
    <h1 className="page-title">Anomaly Detection</h1>
    {id && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)
      ? <LoadAnalysis key={id} id={id} />
      : <section className="mt-6"><p>{id ? 'This dataset link is invalid.' : 'Prepare a dataset in Trend Explorer, then choose View anomalies.'}</p>
        <Link className="button-primary mt-4 inline-flex" to="/trend-explorer">Open Trend Explorer</Link></section>}
  </>
}

function useSavedAnalysis<T>(id: string, active: boolean, load: (id: string, signal: AbortSignal) => Promise<T>) {
  const [result, setResult] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!active || result !== null) return
    const controller = new AbortController()
    setError('')
    load(id, controller.signal).then(data => {
      if (!controller.signal.aborted) setResult(data)
    }).catch(e => { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Analysis unavailable.') })
    return () => controller.abort()
  }, [id, active, result, load, attempt])
  return {result, error, retry: () => setAttempt(n => n+1)}
}

function LoadAnalysis({id}: {id: string}) {
  const [params, setParams] = useSearchParams()
  const changes = params.get('view') === 'change-points'
  const spikes = useSavedAnalysis(id, !changes, loadAnomalies)
  const points = useSavedAnalysis(id, changes, loadChangePoints)
  const current = changes ? points : spikes
  return <>
    <Link className="mt-4 inline-block text-sm text-teal-800 underline" to={'/trend-explorer?dataset=' + id}>Back to saved dataset</Link>
    <div className="mt-5 flex flex-wrap gap-2" role="group" aria-label="Analysis view">
      {(['spikes-and-drops', 'change-points'] as const).map(view => {
        const active = changes === (view === 'change-points')
        return <button key={view} aria-pressed={active} className={active ? 'button-primary' : 'button-secondary'}
          onClick={() => setParams({dataset: id, view})}>{view === 'change-points' ? 'Change points' : 'Spikes and drops'}</button>
      })}
    </div>
    {current.result && <SaveReport key={String(changes)} ids={[id]} articles={[current.result.source.source_title]} dates={current.result.requested_range} section={changes ? "change_points" : "anomalies"} />}
    {changes && points.result && <ChangePoints data={points.result} />}
    {!changes && spikes.result && <Analysis data={spikes.result} />}
    {!current.result && (current.error ? <ErrorNotice message={current.error} onRetry={current.retry} /> :
      <p role="status" className="mt-4">Analysing the saved calendar…</p>)}
  </>
}

type View = 'actual' | 'trend' | 'seasonal' | 'residual'
const titles: Record<View,string> = {actual:'Actual and expected pageviews', trend:'Trend', seasonal:'Weekly seasonal component', residual:'Residual (actual minus expected)'}

function chartTraces(days: AnomalyDay[], view: View, selected: AnomalyEvent | null): Data[] {
  const dates = days.map(d => d.date)
  const line = (field: View | 'expected', name: string, color: string): Data => ({
    type: 'scatter', mode:'lines+markers', name, x:dates, y:days.map(d => d[field]),
    connectgaps:false, line:{color, width:2}, marker:{size:3}, hovertemplate:'%{x|%Y-%m-%d}<br>%{y:,.2f}',
  })
  if (view !== 'actual') return [line(view, titles[view], '#0f766e')]
  const traces = [line('actual','Actual','#64748b'), line('expected','Expected','#0f766e')]
  for (const direction of ['spike','drop'] as const) {
    const flagged = days.filter(d => d.direction === direction)
    traces.push({type:'scatter', mode:'markers', name:direction === 'spike' ? 'Spike' : 'Drop',
      x:flagged.map(d => d.date), y:flagged.map(d => d.actual),
      marker:{symbol:direction === 'spike' ? 'triangle-up' : 'triangle-down', size:11, color:direction === 'spike' ? '#b45309' : '#6d28d9'}})
  }
  if (selected) traces.push({type:'scatter', mode:'markers', name:'Selected event', x:[selected.representative_date],
    y:[selected.actual], marker:{symbol:'circle-open', size:20, color:'#111827', line:{width:2}}})
  return traces
}

function Analysis({data}: {data: AnomalyResult}) {
  const [view, setView] = useState<View>('actual')
  const [selected, setSelected] = useState<AnomalyEvent | null>(null)
  const traces = useMemo(() => chartTraces(data.days, view, selected), [data.days, view, selected])
  return <section className="mt-5 space-y-5">
    <div><h2 className="text-xl font-semibold">{data.source.source_title}</h2>
      <p className="mt-1 text-sm">{data.requested_range.start} to {data.requested_range.end} UTC · {data.quality.status} coverage · {data.quality.freshness} at capture</p></div>
    <p className="text-sm"><strong>{data.eligible_days} of {data.observed_days} observed days eligible.</strong> Each fit uses observations across a run of at least {data.settings.min_run_days} consecutive days. Detection is retrospective.</p>
    <section><h3 className="font-semibold">Weekday profile</h3>
      <dl className="mt-2 grid grid-cols-2 gap-3 border-y border-slate-200 py-3 text-sm sm:grid-cols-4 xl:grid-cols-7">
        {data.weekday_profile.map(w => <div key={w.weekday}><dt>{w.weekday}</dt><dd className="font-semibold">{format(w.median)}</dd>
          <dd className="text-xs text-slate-600">Median views · {w.count} days</dd></div>)}</dl></section>
    {data.observed_days > 0 && <>
      <label className="block text-sm">Chart series <select className="ml-2 rounded border p-2" value={view} onChange={e => setView(e.target.value as View)}>
        {(Object.keys(titles) as View[]).map(k => <option key={k} value={k} disabled={k !== 'actual' && !data.eligible_days}>{titles[k]}</option>)}</select></label>
      <LineChart key={view} traces={traces} title={titles[view]} axis="Daily pageviews"
        description="Lines break at missing dates. Model components are available only within eligible runs." />
    </>}
    {data.observed_days === 0 && <p>No daily pageviews were observed in this snapshot.</p>}
    <h3 className="font-semibold">Unusual events</h3>
    {data.status === 'insufficient_history' ? <p>Insufficient eligible history. A run of 42 observed days is required.</p>
      : data.status === 'no_events' ? <p>No unusual events detected.</p> :
      <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr>
        {['Event','Start','End','Days','Representative date','Difference','News'].map(h => <th key={h} className={cell}>{h}</th>)}</tr></thead><tbody>
        {data.events.map(e => <tr key={e.start}><td className={cell}><button className="button-secondary capitalize" aria-pressed={selected === e}
          aria-label={'Show ' + e.direction + ' on ' + e.representative_date} onClick={() => {setSelected(e); setView('actual')}}>{e.direction}</button></td>
          {[e.start,e.end,e.duration,e.representative_date,signed(e.difference)].map((v,i) => <td key={i} className={cell}>{v}</td>)}
          <td className={cell}>{e.direction === 'spike' && <Link className="whitespace-nowrap text-teal-800 underline"
            to={'/event-intelligence?dataset='+data.snapshot_id+'&event_start='+e.start}>Investigate news</Link>}</td>
        </tr>)}</tbody></table></div>}
    {selected && <p role="status" className="rounded border p-3 text-sm"><strong>{selected.representative_date} · {selected.direction}</strong>
      {' · Actual '}{format(selected.actual)}{' · Expected '}{format(selected.expected)}{' · Difference '}{signed(selected.difference)}
      {' · '}{selected.percentage_difference === null ? 'Percentage unavailable' : signed(selected.percentage_difference) + '%'}
      {' · '}{selected.detection_rule === 'robust_mad' ? 'Robust MAD score' : 'Absolute/relative fallback'}</p>}
    <div className="text-sm text-slate-600">{data.warnings.map((w,i) => <p className="mt-2" key={i}>{w.message}</p>)}</div>
    <small className="text-slate-500">{data.method_version}</small>
  </section>
}
