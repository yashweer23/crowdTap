import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ErrorNotice } from '../components/ErrorNotice'
import { NewsList } from '../components/NewsList'
import { SaveReport } from '../components/SaveReport'
import { investigate, loadSpikes, recentDatasets } from '../services/api'
import type { Investigation, NewsEvent, NewsEvents, RecentDataset } from '../types/api'

const link = 'text-sm text-teal-800 underline'
const control = 'mt-1 block w-full rounded border border-slate-300 bg-white p-2'
const validId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i

export function EventIntelligence() {
  const [params, setParams] = useSearchParams()
  const id = params.get('dataset')
  const start = params.get('event_start')
  return <>
    <p className="eyebrow">Saved dataset analysis</p>
    <h1 className="page-title">Event Intelligence</h1>
    <p className="mt-2 text-sm text-slate-600">Look for news coverage around a spike in Wikipedia pageviews. Coinciding headlines cannot establish what caused a spike.</p>
    {id && validId.test(id)
      ? <SpikePicker key={id} id={id} start={start} select={event_start=>setParams({dataset:id, event_start})} />
      : <DatasetPicker invalid={!!id} open={dataset=>setParams({dataset})} />}
  </>
}

function DatasetPicker({invalid, open}: {invalid: boolean; open: (id:string)=>void}) {
  const [recent, setRecent] = useState<RecentDataset[]>()
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  const [id, setId] = useState('')
  useEffect(()=>{
    const c = new AbortController()
    setError('')
    recentDatasets(c.signal).then(r=>{if (!c.signal.aborted) setRecent(r.datasets)})
      .catch(e=>{if (!c.signal.aborted) setError(e.message)})
    return ()=>c.abort()
  },[attempt])
  return <section className="mt-6 space-y-4">
    <h2 className="text-lg font-semibold">Open a saved dataset</h2>
    {invalid && <p role="alert">Invalid dataset link. Choose a saved dataset below.</p>}
    {error ? <ErrorNotice message={error} onRetry={()=>retry(x=>x+1)} /> :
      !recent ? <p role="status">Loading datasets…</p> : recent.length ?
      <label className="block max-w-xl text-sm">Recent datasets
        <select className={control} value="" onChange={e=>open(e.target.value)}>
          <option value="" disabled>Choose a dataset</option>
          {recent.map(d=><option key={d.id} value={d.id}>{d.title} · {d.dates.start} to {d.dates.end} · {d.id.slice(0,8)}</option>)}
        </select></label> : <p>No saved datasets yet.</p>}
    <form className="flex max-w-xl flex-wrap items-end gap-2 text-sm" onSubmit={e=>{e.preventDefault(); open(id.trim())}}>
      <label className="grow">Dataset ID<input className={control} required value={id} onChange={e=>setId(e.target.value)} /></label>
      <button className="button-secondary" disabled={!validId.test(id.trim())}>Open dataset</button>
    </form>
    <Link className={link} to="/trend-explorer">Prepare a dataset in Trend Explorer</Link>
  </section>
}

function SpikePicker({id, start, select}: {id:string; start:string|null; select:(start:string)=>void}) {
  const [data, setData] = useState<NewsEvents>()
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  useEffect(()=>{
    const c = new AbortController()
    setError('')
    loadSpikes(id, c.signal).then(r=>{if (!c.signal.aborted) setData(r)})
      .catch(e=>{if (!c.signal.aborted) setError(e.status === 404 ? 'Saved dataset not found.' : e.message)})
    return ()=>c.abort()
  },[id,attempt])
  const spike = data?.events.find(e=>e.start===start)
  return <section className="mt-5 space-y-4">
    <div className="flex flex-wrap gap-4">
      <Link className={link} to="/event-intelligence">Change dataset</Link>
      <Link className={link} to={'/anomaly-detection?dataset='+id}>View spikes and drops</Link>
    </div>
    {error ? <ErrorNotice message={error} onRetry={()=>retry(x=>x+1)} /> :
      !data ? <p role="status">Reading saved spikes…</p> : <>
        <h2 className="text-xl font-semibold"><a className="underline underline-offset-4" href={data.source.article_url} target="_blank" rel="noreferrer">{data.source.source_title}</a></h2>
        <p className="text-sm text-slate-600">{data.requested_range.start} to {data.requested_range.end} UTC · saved dataset {id.slice(0,8)}</p>
        {!data.events.length ? <p>{data.status==='insufficient_history' ? 'Spike detection needs 42 consecutive observed days.' : 'No positive spikes were detected in this dataset.'}</p> :
          <label className="block max-w-xl text-sm">Detected spike
            <select value={spike?.start ?? ''} className={control} onChange={e=>select(e.target.value)}>
              <option disabled value="">Choose a spike</option>
              {data.events.map(e=><option key={e.start} value={e.start}>{e.start} to {e.end} · {e.views.toLocaleString()} views on {e.peak_date}</option>)}
            </select></label>}
        {start && !spike && <p role="alert">This event is not a positive spike in the saved dataset.</p>}
        {spike && <Search key={spike.start} data={data} spike={spike} />}
      </>}
  </section>
}

function Search({data, spike}: {data:NewsEvents; spike:NewsEvent}) {
  const [phrase, setPhrase] = useState(data.suggestion)
  const [result, setResult] = useState<Investigation>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const current = useRef<AbortController|null>(null)
  useEffect(()=>()=>current.current?.abort(),[])
  async function search() {
    if (current.current) return
    const c = new AbortController()
    current.current = c
    setBusy(true)
    setError('')
    setResult(undefined)
    try {
      const r = await investigate(data.snapshot_id, spike.start, phrase.trim(), c.signal)
      if (!c.signal.aborted) setResult(r)
    } catch(e) {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : 'Search unavailable.')
    } finally {
      current.current = null
      if (!c.signal.aborted) setBusy(false)
    }
  }
  return <>
    <div className="space-y-2 border-y border-slate-200 py-4 text-sm">
      <p><strong>{spike.views.toLocaleString()} observed pageviews</strong> · peak deviation on {spike.peak_date}</p>
      <p>GDELT search window · {spike.window.start} through {spike.window.end} UTC</p>
      <form className="flex max-w-xl flex-wrap items-end gap-2" onSubmit={e=>{e.preventDefault(); void search()}}>
        <label className="grow">Search phrase<input className={control} disabled={busy} value={phrase} required minLength={2} maxLength={80}
          onChange={e=>{setPhrase(e.target.value); setResult(undefined); setError('')}} /></label>
        <button className="button-primary" disabled={busy || phrase.trim().length<2}>{busy ? 'Searching…' : 'Search news'}</button>
      </form>
      <p className="text-xs text-slate-600">Use a specific phrase for ambiguous names, such as “Python programming”. Only Search news sends a query to GDELT.</p>
    </div>
    {error && <ErrorNotice message={error} onRetry={search} />}
    {result && <section className="space-y-2">
      <h3 className="font-semibold" role="status">“{result.query}” · {result.examined} examined · {result.retained} retained</h3>
      <p className="text-sm">{result.message}</p>
      <p className="text-xs text-slate-600">{result.provider} · limit {result.limit} · {result.retrieved_at ? 'Retrieved '+result.retrieved_at.slice(0,19).replace('T',' ')+' UTC' : 'No provider request'}</p>
      <SaveReport key={result.id} ids={[data.snapshot_id]} articles={[data.source.source_title]} dates={data.requested_range}
        investigation={result} eventStart={spike.start} />
      <NewsList articles={result.articles} />
    </section>}
  </>
}
