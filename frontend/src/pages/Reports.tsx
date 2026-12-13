import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { ErrorNotice } from '../components/ErrorNotice'
import { readReport, recentReports, retryReport } from '../services/api'
import { NewsList } from '../components/NewsList'
import { sectionNames, type FrozenReport, type ReportDetail, type ReportStatus } from '../types/reports'

const msg = (err: unknown) => err instanceof Error ? err.message : 'Reports are unavailable.'
const link = 'text-sm font-medium text-teal-800 underline underline-offset-2'
const pending = (r: ReportStatus) => r.state === 'queued' || r.state === 'running'

export function RecentReports({completed=false}: {completed?: boolean}) {
  const [rows,setRows] = useState<ReportStatus[] | null>(null)
  const [error,setError] = useState('')
  const [attempt,retry] = useState(0)
  useEffect(()=>{
    const ctrl = new AbortController()
    let timer: number
    async function fetchList() {
      try {
        const {reports} = await recentReports(completed, ctrl.signal)
        if (ctrl.signal.aborted) return
        setRows(reports)
        setError('')
        if (reports.some(pending)) timer = window.setTimeout(fetchList, 3000)
      } catch (e) { if (!ctrl.signal.aborted) setError(msg(e)) }
    }
    void fetchList()
    return ()=>{ctrl.abort(); clearTimeout(timer)}
  },[attempt,completed])
  return <section className="mt-6 border-t border-slate-200 pt-5">
    <h2 className="text-lg font-semibold">{completed ? 'Recent completed reports' : 'Recent reports'}</h2>
    {error && <ErrorNotice message={error} onRetry={()=>retry(n=>n+1)} />}
    {!error && !rows && <p role="status">Loading reports…</p>}
    {rows?.length === 0 && <p className="mt-2 text-sm text-slate-600">No {completed ? 'completed' : 'saved'} reports yet. Save an Explorer dataset or a comparison as a report.</p>}
    <ul className="divide-y divide-slate-200">{rows?.map(r=><li key={r.id} className="py-3">
      <Link className={link} to={'/reports/'+r.id}>{r.title}</Link>
      <span className="ml-3 text-xs capitalize">{r.state}{pending(r) && ' · '+r.stage}</span>
      <p className="mt-1 text-sm">{r.articles.join(' / ')} · {r.requested_range.start} to {r.requested_range.end} UTC</p>
      <p className="text-xs text-slate-600">{r.included.map(s=>sectionNames[s]).join(' · ')}</p>
    </li>)}</ul>
    {completed && <Link className={link} to="/reports">All reports</Link>}
  </section>
}

function SavedEvidence({r, route}: {r:FrozenReport; route:string}) {
  const downloads = [['markdown','Markdown'], ['json','JSON'], ['observations','Observations CSV']]
  if (r.included.includes('forecasting')) downloads.push(['forecast','Forecast CSV'])
  const opt = r.settings
  return <div className="mt-5 space-y-6">
    {r.synthetic_demo && <p className="rounded border border-amber-300 bg-amber-50 p-3 text-sm">Synthetic demonstration · All counts and dates belong to the reproducible example.</p>}
    <section><h2 className="text-lg font-semibold">Findings</h2><ul className="mt-2 list-disc space-y-2 pl-5">{r.findings.map(f=><li key={f.section}>{f.text}{' '}
      <a className={link} href={'#'+f.section}>Evidence</a></li>)}</ul></section>
    <nav aria-label="Report downloads" className="flex flex-wrap gap-2">{downloads.map(([format,title])=>
      <a className="button-secondary" key={format} download href={'/api/v1/reports/'+route+'/exports/'+format}>{title}</a>)}</nav>
    <section className="space-y-4"><h2 className="text-lg font-semibold">Saved evidence</h2>
      {r.included.map(k=>{
        const s = r.sections[k]
        if (!s) return null
        return <article id={k} key={k} className="scroll-mt-4 border-t border-slate-200 pt-3">
          <h3 className="font-semibold">{sectionNames[k]}</h3>
          <p className="text-xs text-slate-600">{s.method_version} · {s.status === 'limited' ? 'Some estimates unavailable' : 'Generated'}</p>
          {k==='forecasting' && <p className="text-sm">{opt.forecast?.horizon} days · {opt.forecast?.advanced ? 'Prophet and XGBoost included' : 'Standard models'} · inspected model {opt.forecast?.inspected_model}</p>}
          {k==='comparison' && <p className="text-sm">Chart {opt.comparison?.mode} · correlation of {opt.comparison?.correlation}</p>}
          <ul className="mt-2 space-y-1 text-sm">{s.evidence?.map((l,i)=><li key={i}>{l}</li>)}</ul>
          {k==='similarity' && r.sections.similarity && <Link className={link}
            to={'/similarity?result='+r.sections.similarity.result.id}>Open frozen shape comparison</Link>}
          {k==='news' && r.sections.news?.result && <NewsList articles={r.sections.news.result.articles} />}
        </article>
      })}
    </section>
    <section><h2 className="text-lg font-semibold">Sources and observations</h2>
      {r.snapshots.map(s=>{const p=s.payload; return <details key={s.id} className="mt-3 rounded border bg-white p-3 text-sm">
        <summary className="cursor-pointer font-medium">{p.source.source_title} · {p.quality.observed_count}/{p.quality.expected_count} days observed</summary>
        {p.source.article_url && <a className={link} href={p.source.article_url} rel="noreferrer" target="_blank">Source article</a>}
        <p>{p.source.project} · {p.source.access} · {p.source.agent} · {p.source.granularity} · {p.quality.freshness} at capture</p>
        <p className="break-all text-xs">Captured {s.created_at} · snapshot {s.id} · SHA-256 {s.content_hash}</p>
        {p.warnings.map((w,i)=><p className="mt-1 text-sm" key={i}>{w.message}</p>)}
        <table className="mt-3 text-left"><caption>First {Math.min(10,p.observations.length)} calendar days</caption>
          <thead><tr><th className="pr-6">Date (UTC)</th><th>Observed pageviews</th></tr></thead>
          <tbody>{p.observations.slice(0,10).map(o=><tr key={o.date}><td className="pr-6">{o.date}</td><td>{o.missing ? 'Missing' : o.views?.toLocaleString()}</td></tr>)}</tbody>
        </table></details>})}
    </section>
    <details className="text-xs text-slate-600"><summary>Report details</summary>
      <p>{r.format_version} · {r.id} · saved {r.created_at}</p><p>Sections omitted: {Object.entries(r.sections)
        .filter(([,s])=>s.status==='not_requested').map(([k])=>sectionNames[k as keyof typeof sectionNames]).join(', ') || 'None'}</p></details>
  </div>
}

function Detail({id}: {id:string}) {
  const [data,setData] = useState<ReportDetail | null>(null)
  const [error,setError] = useState('')
  const [attempt,reload] = useState(0)
  const [retrying,setRetrying] = useState(false)
  useEffect(()=>{
    const ctrl = new AbortController()
    let timer: number
    async function refresh() {
      try {
        const r = await readReport(id,ctrl.signal)
        if (ctrl.signal.aborted) return
        setError('')
        setData(r)
        if (pending(r)) timer = window.setTimeout(refresh,2000)
      } catch (e) {if (!ctrl.signal.aborted) setError(msg(e))}
    }
    void refresh()
    return ()=>{ctrl.abort(); clearTimeout(timer)}
  },[id,attempt])
  async function retry() {
    setRetrying(true)
    try { await retryReport(id,new AbortController().signal); reload(n=>n+1) }
    catch(e){setError(msg(e))}
    finally{setRetrying(false)}
  }
  return <><Link className={link} to="/reports">All reports</Link>
    <h1 className="page-title">{data?.title ?? 'Saved report'}</h1>
    {!data && !error && <p role="status">Loading report…</p>}
    {error && <ErrorNotice message={error} onRetry={()=>reload(n=>n+1)} />}
    {data && <><p className="mt-2 text-sm">{data.articles.join(' / ')} · {data.requested_range.start} to {data.requested_range.end} UTC</p>
      <p className="text-xs text-slate-600">{data.included.map(k=>sectionNames[k]).join(' · ')}</p>
      {pending(data) && <p role="status" className="mt-4 capitalize">{data.state} · {data.stage}. You can reopen this link later.</p>}
      {data.state==='failed' && <div role="alert" className="mt-4"><p>Generation failed during {data.stage}. {data.error}</p>
        <button className="button-secondary mt-2" disabled={retrying} onClick={()=>void retry()}>Retry saved request</button></div>}
      {data.report && <SavedEvidence r={data.report} route={id} />}</>}
  </>
}

export function Reports() {
  const {id} = useParams()
  return id ? <Detail key={id} id={id} /> : <>
    <h1 className="page-title">Reports</h1>
    <p className="mt-3 text-sm text-slate-600">Reopen saved findings and download their supporting data.</p>
    <Link className={link} to="/reports/demo">Open synthetic demonstration</Link>
    <RecentReports />
  </>
}

