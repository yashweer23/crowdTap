import { SaveReport } from './SaveReport'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import type { Data } from 'plotly.js'
import { loadDecay } from '../services/api'
import type { DecayResult } from '../types/api'
import { ErrorNotice } from './ErrorNotice'
import { LineChart } from './LineChart'

const fmt = (value:number | null) => value === null ? 'Unavailable' : value.toLocaleString(undefined,{maximumFractionDigits:2})
const cell = 'border-b border-slate-200 px-3 py-2 text-left'
const query = (dataset:string, event_start:string) => new URLSearchParams({dataset,view:'decay',event_start})

export function AttentionDecay({id}: {id:string}) {
  const [params,setParams] = useSearchParams()
  const start = params.get('event_start')
  const [data,setData] = useState<DecayResult | null>(null)
  const [failure,setFailure] = useState<{key:string | null; message:string} | null>(null)
  const [attempt,retry] = useState(0)
  const latest = useRef<DecayResult | null>(null)
  useEffect(() => {
    if (start === null && latest.current?.selected) {
      setParams(query(id,latest.current.selected.start), {replace:true})
      return
    }
    if (data && (data.selected?.start ?? null) === start) return
    const controller = new AbortController()
    setFailure(null)
    loadDecay(id,start,controller.signal).then(result => {
      if (controller.signal.aborted) return
      if (start === null) latest.current = result
      setData(result)
      if (start === null && result.selected) setParams(query(id,result.selected.start),{replace:true})
    }).catch(e => { if (!controller.signal.aborted) setFailure({key:start,message:e instanceof Error ? e.message : 'Decay analysis unavailable.'}) })
    return () => controller.abort()
  },[id,start,attempt,data,setParams])
  if (failure && failure.key === start) return <><ErrorNotice message={failure.message} onRetry={() => retry(n=>n+1)} />
    <Link className="button-secondary mt-3 inline-flex" to={'?dataset='+id+'&view=decay'}>Open latest spike</Link></>
  if (!data || (data.selected?.start ?? null) !== start) return <p className="mt-4" role="status">Inspecting spike and follow-up…</p>
  return <DecayView data={data} />
}

function DecayView({data}: {data:DecayResult}) {
  const {selected:e,fit,crossing:c} = data
  const traces = useMemo<Data[]>(() => {
    if (!e || !c || !fit) return []
    const dates = data.days.map(d=>d.date)
    const lines:Data[] = [{type:'scatter',mode:'lines+markers',name:'Weekly adjusted views',
      x:dates,y:data.days.map(d=>d.adjusted),connectgaps:false,line:{color:'#64748b'},marker:{size:3}}]
    const lineEnd = e.window_end
    for (const [name,start,value,color] of [
      ['Pre-event baseline',e.reference.start,e.reference.median,'#334155'],
      ['Halfway threshold',e.peak_date,c.threshold,'#7c3aed'],
    ] as const) {
      if (value !== null) lines.push({type:'scatter',mode:'lines',name,x:[start,lineEnd],y:[value,value],line:{color,dash:'dot'}})
    }
    if (data.days.some(d=>d.fitted!==null)) lines.push({type:'scatter',mode:'lines',name:fit.half_life===null ? 'Rejected fit' : 'Fitted decay',
      x:dates,y:data.days.map(d=>d.fitted),connectgaps:false,line:{color:'#0f766e',width:3,dash:fit.half_life===null?'dash':'solid'}})
    lines.push({type:'scatter',mode:'markers',name:'Day 0',x:[e.peak_date],y:[e.peak],marker:{size:11,color:'#b45309',symbol:'diamond'}})
    return lines
  },[data.days,e,c,fit])
  return <section className="mt-5 space-y-5">
    <header><h2 className="text-xl font-semibold">{data.source.source_title}</h2>
      <p className="text-sm text-slate-600">{data.requested_range.start} to {data.requested_range.end} UTC · {data.quality.status} coverage · {data.quality.freshness} at capture</p></header>
    <SaveReport key={e?.start ?? "latest"} ids={[data.snapshot_id]} articles={[data.source.source_title]} dates={data.requested_range} section="decay" eventStart={e?.start} />
    {e && c && fit ? <>
      <div className="grid gap-4 border-y border-slate-200 py-4 sm:grid-cols-2">
        <div><h3 className="text-sm">First observed crossing</h3><p className="text-xl font-semibold">
          {c.elapsed_days === null ? c.reason : fmt(c.elapsed_days)+' days'}</p>
          {c.date && <p className="text-sm">{c.date} UTC</p>}
          <p className="text-sm">Halfway threshold · {fmt(c.threshold)} adjusted views</p></div>
        <div><h3 className="text-sm">Fitted half-life</h3><p className="text-xl font-semibold">{fit.half_life===null ? fit.status : fmt(fit.half_life)+' days'}</p>
          <p className="text-sm">{fit.reason || fit.status}</p>
          {(fit.lower!==null || fit.upper!==null) && <p className="mt-1 text-sm">Approximate 95% interval · {fmt(fit.lower)} to {fmt(fit.upper)} days, conditional on the fixed baseline and exponential model.</p>}</div>
      </div>
      <LineChart traces={traces} title="Spike and subsequent attention" axis="Weekly adjusted daily pageviews" description="Day 0 marks the highest adjusted count in the selected spike." />
      <div className="space-y-1 text-sm">
        <p>Baseline {fmt(e.reference.median)} views · {e.reference.usable_days} usable days from {e.reference.start} to {e.reference.end}</p>
        <p>Observed peak excess {fmt(e.excess)} views · peak {fmt(e.peak)} views on {e.peak_date}</p>
        <p>Fit window {e.peak_date} to {e.window_end} · {e.sample_count} observations · ended at {e.end_reason.toLowerCase()}</p>
        {fit.amplitude!==null && <p>Fitted amplitude {fmt(fit.amplitude)} views · decay rate {fmt(fit.rate)} per day · residual RMSE {fmt(fit.rmse)} views</p>}
      </div>
      <div className="overflow-x-auto"><table className="w-full text-sm tabular-nums"><caption className="text-left font-semibold">Positive spike events</caption>
        <thead><tr>{['Start (UTC)','End','Peak (day 0)','Peak excess (views)','Follow-up (days)'].map(h=><th key={h} className={cell}>{h}</th>)}</tr></thead>
        <tbody>{[...data.events].reverse().map(event=><tr key={event.start} className={event.start===e.start?'bg-teal-50':''}>
          <th scope="row" className={cell}><Link aria-current={event.start===e.start?'page':undefined} className="text-teal-800 underline" to={'?'+query(data.snapshot_id,event.start)}>{event.start}</Link></th>
          <td className={cell}>{event.end}</td><td className={cell}>{event.peak_date}</td><td className={cell}>{fmt(event.excess)}</td><td className={cell}>{event.followup}</td></tr>)}</tbody>
      </table></div>
    </> : <p>No positive spikes were detected in the eligible observations of this snapshot.</p>}
    <details><summary>Snapshot and source warnings</summary><p className="mt-2 break-all text-xs">{data.method_version} · {data.snapshot_id} · SHA-256 {data.content_hash}</p>
      {data.warnings.map((w,i)=><p className="mt-2 text-sm" key={i}>{w.message}</p>)}</details>
  </section>
}
