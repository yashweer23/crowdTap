import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import type { Data } from 'plotly.js'
import { LineChart } from '../components/LineChart'
import { ErrorNotice } from '../components/ErrorNotice'
import { SaveReport } from '../components/SaveReport'
import { findSimilar, loadDataset, loadSimilarity } from '../services/api'
import type { DatasetSnapshot, ShapeMethod, ShapeResult, ShapeWindow } from '../types/api'

const link = 'text-sm text-teal-800 underline underline-offset-2'
const input = 'mt-1 block rounded border border-slate-300 bg-white px-3 py-2'
const valid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i
const explorer = (id:string) => '/trend-explorer?dataset='+id
const stamp = (iso:string) => new Date(iso).toISOString().slice(0,16).replace('T',' ')+' UTC'
const add = (start:string, i:number) => new Date(Date.parse(start)+86400000*i).toISOString().slice(0,10)
const methodName = (m:ShapeMethod) => m==='dtw' ? 'Constrained DTW' : 'Z-normalized Euclidean'

export function Similarity() {
  const [params] = useSearchParams()
  const result = params.get('result')
  const id = result ?? params.get('dataset')
  return <>
    <p className="eyebrow">Trend Explorer · Saved datasets</p>
    <h1 className="page-title">Find similar patterns</h1>
    <p className="mt-2 max-w-3xl text-sm text-slate-600">Compare the shape of daily attention with earlier episodes on other monitored articles. These retrospective matches cannot predict what happens next.</p>
    {id && valid.test(id) ? <Open key={params.toString()} id={id} frozen={!!result} /> :
      <p className="mt-6">Choose a saved dataset in <Link to="/trend-explorer" className={link}>Trend Explorer</Link>.</p>}
  </>
}

function Open({id, frozen}:{id:string; frozen:boolean}) {
  const [data, setData] = useState<DatasetSnapshot|ShapeResult>()
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  useEffect(()=>{
    const c = new AbortController()
    setError('')
    const request = frozen ? loadSimilarity(id,c.signal) : loadDataset(id,c.signal)
    request.then(value=>{if (!c.signal.aborted) setData(value)})
      .catch(e=>{if (!c.signal.aborted) setError(e.status===404 ? 'This saved link could not be found.' : e.message)})
    return ()=>c.abort()
  },[id,frozen,attempt])
  if (error) return <ErrorNotice message={error} onRetry={()=>retry(n=>n+1)} />
  if (!data) return <p className="mt-6" role="status">Reading saved evidence…</p>
  return 'payload' in data ? <Query snapshot={data} /> : <Results data={data} />
}

function Query({snapshot}:{snapshot:DatasetSnapshot}) {
  const [params,setParams] = useSearchParams()
  const {requested_range:dates,source,observations} = snapshot.payload
  const [end,setEnd] = useState(params.get('end') || dates.end)
  const [length,setLength] = useState(params.get('length')==='28' ? 28 : 14)
  const [method,setMethod] = useState<ShapeMethod>(params.get('method')==='dtw' ? 'dtw' : 'euclidean')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const current = useRef<AbortController|null>(null)
  useEffect(()=>()=>current.current?.abort(),[])
  const days = observations.findIndex(d=>d.date===end)+1
  const window = days>=length ? observations.slice(days-length,days) : []
  const gaps = window.filter(d=>d.missing)
  async function submit() {
    if (current.current || !window.length || gaps.length) return
    const c = new AbortController()
    current.current = c
    setBusy(true)
    setError('')
    try {
      const r = await findSimilar(snapshot.id,end,length,method,c.signal)
      if (!c.signal.aborted) setParams({result:r.id})
    } catch(e) {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : 'Comparison failed.')
    } finally {
      current.current = null
      if (!c.signal.aborted) setBusy(false)
    }
  }
  return <section className="mt-6 space-y-4">
    <Link className={link} to={explorer(snapshot.id)}>Back to saved dataset</Link>
    <h2 className="text-xl font-semibold">{source.source_title}</h2>
    <p className="text-sm">Saved observations · {dates.start} to {dates.end} UTC</p>
    <form onSubmit={e=>{e.preventDefault(); void submit()}} onChange={()=>setError('')}>
      <fieldset className="flex flex-wrap items-end gap-4 text-sm" disabled={busy}>
        <label>End date (UTC)<input className={input} type="date" required min={dates.start} max={dates.end} value={end}
          onChange={e=>{setEnd(e.target.value); if (observations.findIndex(d=>d.date===e.target.value)<27) setLength(14)}} /></label>
        <label>Window<select className={input} value={length} onChange={e=>setLength(Number(e.target.value))}>
          <option value={14}>14 days</option><option disabled={days<28} value={28}>28 days</option>
        </select></label>
        <label>Distance<select className={input} value={method} onChange={e=>setMethod(e.target.value as ShapeMethod)}>
          <option value="euclidean">Z-normalized Euclidean</option><option value="dtw">Dynamic Time Warping (±2 days)</option>
        </select></label>
        <button className="button-primary" disabled={!window.length || !!gaps.length || busy}>{busy ? 'Matching…' : 'Find matches'}</button>
      </fieldset>
    </form>
    {!window.length ? <p role="status">Choose an end date with at least {length} calendar days in this snapshot.</p> : <>
      <p className="text-sm">Query · {window[0].date} to {end} UTC</p>
      {!!gaps.length && <p role="alert" className="text-sm text-amber-900">Choose a complete window. Missing days include {gaps.slice(0,5).map(g=>g.date).join(', ')}.</p>}
    </>}
    {error && <ErrorNotice message={error} />}
    <p className="max-w-2xl text-sm text-slate-600">Euclidean compares the same elapsed days. DTW can align peaks up to two days apart. Both scale each window separately. Flat windows amplify measurement noise and are excluded.</p>
    <History start={window[0]?.date} />
  </section>
}

function History({start}:{start?:string}) {
  return <details className="rounded border border-slate-200 bg-white p-4 text-sm">
    <summary className="cursor-pointer font-medium text-teal-800">How to add reference history</summary>
    <p className="mt-3">Searches use only saved snapshots. One 28-day discovery refresh leaves at most 14 earlier days for a final 14-day query, and none for a full 28-day query on the same dates.</p>
    {start && <p className="mt-2">To collect older history, run this separately from the project folder, then start a new search. This command contacts Wikimedia.</p>}
    {start && <code className="mt-3 block break-words bg-slate-50 p-2">docker compose run --rm report-worker python -m app.references --end {add(start,-1)}</code>}
  </details>
}

function Results({data}:{data:ShapeResult}) {
  const {query:q, scope:s, policy:p, matches} = data
  const again = new URLSearchParams({dataset:q.snapshot_id,end:q.end,length:String(data.length),method:data.method})
  return <section className="mt-6 space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <Link className={link} to={explorer(q.snapshot_id)}>Open query snapshot</Link>
      <Link to={'/similarity?'+again} className="button-secondary">New search</Link>
    </div>
    <h2 className="text-xl font-semibold">{q.title}</h2>
    <p>{q.start} to {q.end} UTC · {data.length} days · {methodName(data.method)}</p>
    <p className="text-sm">Frozen {stamp(data.created_at)} · Query snapshot captured {stamp(q.captured_at)}. Captures may postdate the periods shown.</p>
    <div className="space-y-2 border-y border-slate-200 py-4 text-sm">
      <p><strong>{s.eligible.toLocaleString()} eligible windows</strong> · {s.articles} other articles · {s.snapshots} snapshots · {s.resolved} of {s.catalogue_size} catalogue identities found locally</p>
      <p>Search period · {s.start} through {s.end} UTC ({p.lookback}-day limit). {s.history_start ? 'Local reference dates span '+s.history_start+' to '+s.history_end+'.' : 'No reference dates in range.'}</p>
      {s.omitted_snapshots>0 && <p className="text-amber-900">Limit of {p.snapshots_per_article} snapshots per article reached. {s.omitted_snapshots} snapshots omitted.</p>}
      <details><summary className="cursor-pointer text-teal-800">Search limits and exclusions</summary>
        <p className="mt-2">{s.examined.toLocaleString()} windows checked · {s.gaps} incomplete · {s.duplicates} duplicates · {s.flat} flat or near-flat. The query article is excluded by page ID.</p>
        <p>At most {p.max_articles} articles and {p.snapshots_per_article} snapshots per article. The newest complete capture wins duplicate dates. Up to {p.max_matches} episodes, with at most {p.max_overlap_days} overlapping days per article.</p>
        <p>Both methods require a population standard deviation of at least {p.min_sd} view and {p.min_relative_sd*100}% of the mean. All eligible windows are scored. {data.method_version} · {s.catalogue_version}</p>
      </details>
    </div>
    {data.reason && <p role="status">{data.reason}</p>}
    <History start={q.start} />
    <SaveReport ids={[q.snapshot_id]} dates={data.requested_range} articles={[q.title]} similarity={data} />
    {!!matches.length && <Episodes data={data} />}
    <p className="break-all text-xs text-slate-500">Saved result {data.id} · Query SHA-256 {q.content_hash}</p>
  </section>
}

function Episodes({data}:{data:ShapeResult}) {
  const [index,select] = useState(0)
  const m = data.matches[index]
  const traces = useMemo<Data[]>(()=>[data.query,m].map((w:ShapeWindow,side)=>{
    const offsets = m.alignment.map(pair=>pair[side])
    return {type:'scatter',mode:'lines+markers',name:side ? 'Match '+(index+1) : 'Query',
      x:offsets.map((_,i)=>i+1), y:offsets.map(i=>w.z[i]), connectgaps:false,
      text:offsets.map(i=>add(w.start,i)+' UTC · day '+(i+1)+' · '+w.values[i].toLocaleString()+' views'),
      hovertemplate:'%{text}<br>z = %{y:.3f}<extra></extra>',
      marker:{size:5},line:{color:side ? '#c05621' : '#0f766e',width:2.5,dash:side ? 'dash' : 'solid'}}
  }),[data,m,index])
  const dtw = data.method==='dtw'
  return <div className="space-y-4">
    <h3 className="text-lg font-semibold">Historical episodes</h3>
    <p className="text-sm text-slate-600">Lower distance means a closer shape. Select an episode to inspect the alignment and subsequent observations.</p>
    <ol className="divide-y divide-slate-200 rounded border border-slate-200 bg-white">
      {data.matches.map((r,i)=><li key={r.snapshot_id+r.start} className={'flex flex-wrap items-center gap-2 p-3 '+(index===i?'bg-teal-50':'')}>
        <button className="grow text-left" aria-pressed={index===i} onClick={()=>select(i)}>
          <strong>{i+1}. {r.title}</strong> · {r.start} to {r.end}
          <span className="mt-1 block text-sm text-slate-600">{methodName(data.method)} · {r.distance.toFixed(4)} · {r.available}/{r.follow_up.length} follow-up days observed</span>
        </button>
        <Link className={link} to={explorer(r.snapshot_id)}>Explore</Link>
      </li>)}
    </ol>
    <div className="rounded border border-slate-200 bg-white px-4 pb-4">
      <LineChart traces={traces} title={data.query.title+' vs '+m.title} axis="Standard deviations from mean"
        numericAxis={dtw ? 'Alignment step' : 'Day in window'}
        description={dtw ? 'A date may repeat when DTW aligns shifted peaks. Hover for real dates and counts.' : 'Each series uses its own window mean and standard deviation. Hover for dates and counts.'} />
      <section className="space-y-2 border-t-2 border-dashed border-slate-300 pt-4">
        <h4 className="font-semibold">After the match ended on {m.end}</h4>
        <p className="text-sm">{m.available} of {m.follow_up.length} permitted days observed. Follow-up stops before {data.query.start} and never affects rank.</p>
        {!m.follow_up.length ? <p>No calendar days between this match and the query.</p> :
          <ol className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4 xl:grid-cols-7">
            {m.follow_up.map(d=><li className="rounded bg-slate-50 p-2" key={d.date}>
              <div className="text-xs text-slate-600">{d.date}</div>
              <strong>{d.views===null ? (d.outside_snapshot ? 'Outside snapshot' : 'Missing') : d.views.toLocaleString()+' views'}</strong>
            </li>)}
          </ol>}
        <p className="break-all text-xs text-slate-500">Captured {stamp(m.captured_at)} · SHA-256 {m.content_hash}</p>
      </section>
    </div>
  </div>
}
