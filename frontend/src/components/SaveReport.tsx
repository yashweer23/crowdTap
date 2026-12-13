import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { queueReport } from '../services/api'
import { modelNames } from './ForecastChart'
import { sectionNames, type CompareSettings, type Extra, type Inspection, type SaveSettings } from '../types/reports'
import type { DateRange, Horizon } from '../types/api'
import { ErrorNotice } from './ErrorNotice'

interface Props {
  ids: string[]; articles: string[]; dates: DateRange; section?: Extra
  similarity?: {id:string; method:string; length:number}
  investigation?: {id: string; query: string}; eventStart?: string | null; horizon?: Horizon; model?: Inspection; advanced?: boolean; comparison?: CompareSettings
}

const extras: Extra[] = ['anomalies', 'change_points', 'lifecycle', 'decay', 'forecasting']
const models: Inspection[] = ['auto', 'last_value_naive', 'weekly_seasonal_naive', 'ets', 'sarima']

export function SaveReport(props: Props) {
  const navigate = useNavigate()
  const [extrasChosen, choose] = useState<Extra[]>(props.section ? [props.section] : [])
  const [includeSimilarity, setIncludeSimilarity] = useState(false)
  const [includeNews, setIncludeNews] = useState(false)
  const [title, setTitle] = useState('')
  const [horizon, setHorizon] = useState<Horizon>(props.horizon ?? 30)
  const [advanced, setAdvanced] = useState(props.advanced ?? false)
  const [model, setModel] = useState<Inspection>(props.model ?? 'auto')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const current = useRef<AbortController | null>(null)
  const last = useRef({key:'', id:''})
  useEffect(() => () => current.current?.abort(), [])
  async function save() {
    if (current.current) return
    const controller = new AbortController()
    current.current = controller
    setBusy(true)
    setError('')
    const settings: SaveSettings = {title: title.trim() || null, snapshot_ids:props.ids,
      similarity_id: includeSimilarity ? props.similarity?.id : undefined,
      investigation_id: includeNews ? props.investigation?.id : undefined,
      sections: extrasChosen, event_start: extrasChosen.includes('decay') ? props.eventStart ?? null : null,
      forecast: extrasChosen.includes('forecasting') ? {horizon, advanced, inspected_model:model} : null,
      comparison: props.comparison ?? null}
    const key = JSON.stringify(settings)
    try {
      // Keep the action ID if the response was lost, including across a reload of this tab.
      if (last.current.key !== key) {
        let id = crypto.randomUUID() as string
        try {
          const pending = JSON.parse(sessionStorage.getItem('pending-report') ?? 'null')
          if (pending?.key === key) id = pending.id
          sessionStorage.setItem('pending-report', JSON.stringify({key,id}))
        } catch { /* The in-memory action ID also supports retry. */ }
        last.current = {key,id}
      }
      const job = await queueReport(settings, last.current.id, controller.signal)
      if (!controller.signal.aborted) {
        try { sessionStorage.removeItem('pending-report') } catch { /* Storage can be disabled. */ }
        navigate('/reports/'+job.id)
      }
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Could not queue the report.')
    } finally {
      current.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }
  return <details className="my-4 rounded border border-slate-200 bg-white p-4 text-sm">
    <summary className="cursor-pointer font-semibold text-teal-800">Save report</summary>
    <form className="mt-3" onSubmit={e=>{e.preventDefault(); void save()}}>
      <fieldset disabled={busy} className="space-y-3">
        <p>{props.articles.join(' / ')} · {props.dates.start} to {props.dates.end} UTC</p>
        <label className="block">Report title (optional)
          <input className="mt-1 block w-full max-w-lg rounded border p-2" maxLength={180} value={title}
            placeholder="Use article name" onChange={e=>setTitle(e.target.value)} /></label>
        {props.comparison ? <p>Comparison · {props.comparison.mode === 'share' ? 'Share of selected articles’ pageviews' : props.comparison.mode} · correlation of {props.comparison.correlation}</p> :
          <><p>Explorer summary included. Choose additional sections.</p>
          <div className="flex flex-wrap gap-4">{extras.map(k=><label key={k}><input type="checkbox" checked={extrasChosen.includes(k)}
            onChange={e=>choose(e.target.checked ? [...extrasChosen,k] : extrasChosen.filter(s=>s!==k))} /> {sectionNames[k]}</label>)}</div></>}
        {props.similarity && <label className="block"><input type="checkbox" checked={includeSimilarity}
          onChange={e=>setIncludeSimilarity(e.target.checked)} /> Include these {props.similarity.length}-day historical matches
          ({props.similarity.method === 'dtw' ? 'DTW' : 'Euclidean'}) and follow-up</label>}
        {props.investigation && <label className="block"><input type="checkbox" checked={includeNews}
          onChange={e=>setIncludeNews(e.target.checked)} /> Include this news investigation for “{props.investigation.query}”</label>}
        {extrasChosen.includes('decay') && <p>Spike start · {props.eventStart ?? 'Latest detected positive spike'}</p>}
        {extrasChosen.includes('forecasting') && <div className="flex flex-wrap gap-4">
          <label>Horizon <select className="rounded border p-1" value={horizon} onChange={e=>setHorizon(Number(e.target.value) as Horizon)}>
            {[7,30,60,90].map(n=><option key={n} value={n}>{n} days</option>)}</select></label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={advanced} onChange={e=>{
            setAdvanced(e.target.checked)
            if (!e.target.checked && !models.includes(model)) setModel('auto')
          }} />Include Prophet and XGBoost</label>
          <label>Inspected model <select className="rounded border p-1" value={model} onChange={e=>setModel(e.target.value as Inspection)}>
            {(advanced ? models.concat('prophet','xgboost') : models).map(m=><option key={m} value={m}>{m === 'auto' ? 'Auto' : modelNames[m]}</option>)}</select></label></div>}
        <button className="button-primary">{busy ? 'Queuing…' : 'Save report'}</button>
      </fieldset>
    </form>
    {error && <ErrorNotice message={error} />}
  </details>
}

