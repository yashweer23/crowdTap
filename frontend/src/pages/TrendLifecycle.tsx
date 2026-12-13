import { SaveReport } from '../components/SaveReport'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import type { Data } from 'plotly.js'
import { ErrorNotice } from '../components/ErrorNotice'
import { AttentionDecay } from '../components/AttentionDecay'
import { LineChart } from '../components/LineChart'
import { loadLifecycle } from '../services/api'
import type { LifecycleResult, ReferenceWindow } from '../types/api'

const fmt = (n?: number | null) => n == null ? 'Unavailable' : n.toLocaleString(undefined,{maximumFractionDigits:2})
const cell = 'border-b border-slate-200 px-3 py-2 align-top'
function windowText(w: ReferenceWindow) {
  return w.start+' to '+w.end+' · '+w.usable_days+' usable days · median '+fmt(w.median)+
    (w.future_days ? ' · '+w.future_days+' beyond snapshot' : '')+
    (w.missing_dates.length ? ' · missing '+w.missing_dates.join(', ') : '')+
    (w.before_snapshot_days ? ' · '+w.before_snapshot_days+' before snapshot' : '')
}

export function TrendLifecycle() {
  const [params] = useSearchParams()
  const id = params.get('dataset')
  const decay = params.get('view') === 'decay'
  return <>
    <p className="eyebrow">Saved dataset analysis</p><h1 className="page-title">Trend Lifecycle</h1>
    {id && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)
      ? <>
        <Link className="mt-3 inline-block text-sm text-teal-800 underline" to={'/trend-explorer?dataset='+id}>Back to saved dataset</Link>
        <nav aria-label="Lifecycle views" className="mt-5 flex gap-2">
          <Link className={decay ? 'button-secondary' : 'button-primary'} aria-current={decay ? undefined : 'page'} to={'?dataset='+id}>Lifecycle findings</Link>
          <Link className={decay ? 'button-primary' : 'button-secondary'} aria-current={decay ? 'page' : undefined} to={'?dataset='+id+'&view=decay'}>Attention decay</Link>
        </nav>
        {decay ? <AttentionDecay key={id} id={id} /> : <Load key={id} id={id} />}
      </>
      : <div className="mt-5"><p>{id ? 'This dataset link is invalid.' : 'Prepare a dataset in Trend Explorer and choose View lifecycle.'}</p>
        <Link className="button-primary mt-3 inline-flex" to="/trend-explorer">Open Trend Explorer</Link></div>}
  </>
}

function Load({id}: {id:string}) {
  const [data,setData] = useState<LifecycleResult | null>(null)
  const [error,setError] = useState('')
  const [attempt,retry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    loadLifecycle(id,controller.signal).then(r => {
      if (!controller.signal.aborted) setData(r)
    }).catch(e => {if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Analysis unavailable.')})
    return () => controller.abort()
  },[id,attempt])
  return <>
    {data ? <Results data={data} /> : error ? <ErrorNotice message={error} onRetry={() => retry(n=>n+1)} /> : <p role="status">Analysing the saved calendar…</p>}
  </>
}

function Results({data}: {data:LifecycleResult}) {
  const {baseline, spike, seasonality, thresholds:t} = data
  const traces = useMemo<Data[]>(() => {
    const series: Data[] = (['actual','adjusted'] as const).map(field => ({
      type:'scatter', mode:'lines+markers', name:field === 'actual' ? 'Observed' : 'Weekly adjusted',
      x:data.days.map(r=>r.date), y:data.days.map(r=>r[field]), connectgaps:false,
      line:{color:field === 'actual' ? '#94a3b8' : '#0f766e'}, marker:{size:3},
    }))
    if (spike.event) series.push({type:'scatter',mode:'markers',name:'Adjusted peak',
      x:[spike.peak_date],y:[spike.peak],marker:{symbol:'diamond',size:12,color:'#a16207'}})
    return series
  },[data.days,spike])
  const regions = useMemo(() => spike.event ? [
    {...spike.before,color:'#2563eb'}, {...spike.event,color:'#d97706'}, {...spike.after,color:'#16a34a'},
  ].map(r=>({...r,start:r.start < data.requested_range.start ? data.requested_range.start : r.start,
    end:r.end > data.requested_range.end ? data.requested_range.end : r.end})).filter(r=>r.start<=r.end) : [],
  [spike,data.requested_range])
  return <section className="mt-5 space-y-5">
    <header><h2 className="text-xl font-semibold">{data.source.source_title}</h2>
      <p className="text-sm text-slate-600">Retrospective findings · {data.requested_range.start} to {data.requested_range.end} UTC · {data.quality.status} coverage · {data.quality.freshness} at capture</p></header>
    <SaveReport ids={[data.snapshot_id]} articles={[data.source.source_title]} dates={data.requested_range} section="lifecycle" />
    <dl className="grid gap-4 border-y border-slate-200 py-4 md:grid-cols-3">
      {([['Baseline direction',baseline],['Latest spike',spike],['Weekly seasonality',seasonality]] as const).map(([title,f])=>
        <div key={title}><dt className="text-sm text-slate-600">{title}</dt><dd className="font-semibold">{f.label}</dd><dd className="mt-1 text-sm">{f.summary}</dd></div>)}
    </dl>
    <LineChart title="Daily attention" axis="Daily pageviews" traces={traces} regions={regions}
      description={spike.event ? 'Blue shading marks the pre-event window, amber the spike and green the follow-up inside the snapshot.' : 'Weekly adjustment is available on eligible continuous runs.'} />
    <div className="overflow-x-auto"><table className="w-full text-left text-sm"><caption className="text-left text-lg font-semibold">Evidence and rules</caption>
      <thead><tr>{['Finding','Measurements and dates (UTC)','Decision rule'].map(h=><th className={cell} key={h}>{h}</th>)}</tr></thead>
      <tbody><tr><th className={cell}>Baseline</th><td className={cell}>{baseline.weeks ? <>
        {baseline.weeks.map(w=><div key={w.start}>{w.start} – {w.end} · {fmt(w.median)} views</div>)}
        <p>Change {fmt(baseline.change)} views · {baseline.percentage == null ? baseline.percentage_reason : fmt(baseline.percentage)+'%'}</p>
        {baseline.change_points?.map(c=><p key={c.date}>{c.date} · {c.explanation}</p>)}</> : baseline.summary}</td>
        <td className={cell}>Final run ≥ {t.min_run_days} days. Across {t.weeks} weeks, directional change requires {t.direction_steps} aligned steps of ≥ {t.min_week_step} view, no opposing step and a material net change{baseline.effect_threshold != null ? ' of ≥ '+fmt(baseline.effect_threshold)+' views' : ''}.</td></tr>
      <tr><th className={cell}>Spike retention</th><td className={cell}>{spike.event ? <>
        <p>Before · {windowText(spike.before)}</p><p>Event · {spike.event.start} to {spike.event.end}</p>
        <p>Peak · {spike.peak_date} · {fmt(spike.peak)} adjusted views</p><p>After · {windowText(spike.after)}</p>
        <p>Uplift {fmt(spike.uplift)} views · retained {spike.ratio == null ? 'unavailable' : fmt(100*spike.ratio)+'%'}</p>
        {spike.ratio_reason && <p>{spike.ratio_reason}</p>}{spike.overlaps.map(e=><p key={e.start}>Overlapping {e.direction} · {e.start} to {e.end}</p>)}</> : spike.summary}</td>
        <td className={cell}>Complete {t.reference_days}-day windows, excluding the event. Temporary requires a return near baseline and ≤ {fmt(100*t.temporary_max_abs_ratio)}% absolute retention. Elevated requires material uplift and ≥ {fmt(100*t.retained_min_ratio)}% retention.</td></tr>
      <tr><th className={cell}>Weekly pattern</th><td className={cell}>{seasonality.start && <p>{seasonality.start} – {seasonality.end} · {seasonality.observed_days} days</p>}{seasonality.summary}</td>
        <td className={cell}>Typical weekday range ≥ {t.min_seasonal_range} views and ≥ {t.seasonal_noise_multiple} × residual median absolute deviation.</td></tr>
      </tbody></table></div>
    <details><summary>Snapshot and source warnings</summary><p className="break-all text-xs">{data.method_version} · {data.snapshot_id} · SHA-256 {data.content_hash}</p>
      {data.warnings.map((w,i)=><p className="mt-2 text-sm" key={i}>{w.message}</p>)}</details>
  </section>
}
