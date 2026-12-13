import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { ErrorNotice } from '../components/ErrorNotice'
import { loadDiscovery } from '../services/api'
import type { DiscoveryFeed, DiscoveryRun, MonitoredArticle, MonitoredStatus } from '../types/api'

const count = (n:number) => n.toLocaleString()
const change = (n:number) => (n > 0 ? '+' : '') + count(n)
const percent = (n:number) => '+' + n.toLocaleString(undefined, {maximumFractionDigits: 2}) + '%'
const timestamp = (iso:string) => new Date(iso).toISOString().slice(0,16).replace('T',' ') + ' UTC'
const weekday = (iso:string) => new Date(iso+'T00:00:00Z').toLocaleDateString('en', {weekday:'long', timeZone:'UTC'})

export function Discover() {
  const [data, setData] = useState<DiscoveryFeed>()
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  useEffect(()=>{
    const c = new AbortController()
    setError('')
    loadDiscovery(c.signal).then(r=>{if (!c.signal.aborted) setData(r)})
      .catch(e=>{if (!c.signal.aborted) setError(e.message)})
    return ()=>c.abort()
  },[attempt])

  return <>
    <p className="eyebrow">Monitored English Wikipedia articles</p>
    <h1 className="page-title">Discover</h1>
    {error ? <ErrorNotice message={error} onRetry={()=>retry(n=>n+1)} /> :
      !data ? <p role="status" className="mt-6">Reading the latest saved rankings…</p> :
      <section className="mt-4 space-y-5">
        <p className="text-sm text-slate-600">Rankings cover {data.size} monitored articles · {Object.entries(data.categories).map(([category,n])=>category+' '+n).join(' · ')}</p>
        {data.state==='pending'
          ? <p role="status" className="border-t border-slate-200 pt-6">No daily refresh has completed yet.</p>
          : <Results data={data} />}
      </section>}
  </>
}

function Coverage({topics, title}: {topics:MonitoredStatus[]; title:string}) {
  return <details className="text-sm">
    <summary className="cursor-pointer font-medium text-teal-800">{title}</summary>
    <ul className="mt-2 divide-y divide-slate-100">
      {topics.map((t,i)=><li className="flex flex-wrap justify-between gap-1 py-1.5" key={i}>
        <span>{t.title} · {t.category}</span>
        <span className="text-slate-600">{t.reason ?? (t.observed_days+' observed days · '+t.comparable_days+' comparable weekdays')}</span>
      </li>)}
    </ul>
  </details>
}

function Results({data}: {data:DiscoveryRun}) {
  const [category, setCategory] = useState('')
  const matches = (t:{category:string})=>!category || t.category === category
  const spikes = data.spikes.filter(matches)
  const growth = data.momentum.filter(matches)
  const evaluated = data.topics.filter(t=>matches(t) && t.status==='evaluated')
  const p = data.policy
  const failure = data.last_failure
  return <>
    <div className="space-y-3 border-y border-slate-200 py-4 text-sm">
      <div className="flex flex-wrap justify-between gap-2">
        <strong>{data.period.start} to {data.period.end} UTC · {data.evaluated} of {data.size} evaluated</strong>
        <span className="text-slate-600">Last refresh · {timestamp(failure?.finished_at ?? data.refreshed_at)}</span>
      </div>
      {data.stale && <div role="status" className="space-y-2 rounded border border-amber-200 bg-amber-50 p-3 text-amber-950">
        <p><strong>Stale rankings.</strong> {failure ? 'The refresh through '+failure.cutoff+' had no usable data.' : 'The latest catalogue or cutoff is pending.'}
          {' '}Showing the saved publication through {data.period.end}, completed {timestamp(data.refreshed_at)}.</p>
        {failure && <Coverage title="Latest refresh failures" topics={failure.topics} />}
      </div>}
      {data.state==='failed' ? <p role="status">The refresh lacked usable data. No earlier publication is available.</p> :
        data.partial && <p className="text-amber-900">Partial coverage. Some articles or dates were unavailable. Only complete weekday comparisons count toward spikes, and momentum requires all 28 days.</p>}
      <Coverage title="Article coverage and exclusions" topics={data.topics} />
    </div>
    {data.state==='published' && <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Filter rankings by category" className="flex flex-wrap gap-1 rounded-lg bg-slate-200/70 p-1 text-sm">
          {['', ...Object.keys(data.categories)].map(c=><button key={c} aria-pressed={category===c}
            onClick={()=>setCategory(c)} className={'rounded-md px-3 py-1.5 '+(category===c ? 'bg-white font-semibold text-teal-900 shadow-sm' : 'text-slate-600 hover:text-slate-950')}>
            {c || 'All articles'}</button>)}
        </div>
        <span className="text-sm text-slate-600">{evaluated.length} evaluated in this view</span>
      </div>
      {!evaluated.length ? <p role="status">No usable articles in this category for the saved period.</p> :
        <div className="grid items-start gap-5 xl:grid-cols-2">
          <Board title="Largest spikes" size={spikes.length}
            description={`Latest seven days against the previous three matching weekdays. At least ${count(p.min_baseline)} expected views and ${count(p.min_excess)} extra views.`}>
            {spikes.map((s,i)=><Row key={s.snapshot_id} item={s} rank={i+1} value={percent(s.uplift_pct)} label="uplift">
              <p>{weekday(s.peak_date)}, {s.peak_date} received <strong>{count(s.observed)} views</strong>. The previous three {weekday(s.peak_date)}s had a median of {count(s.expected)}.</p>
              <p className="mt-1 font-medium text-slate-800">{change(s.excess)} views above expected</p>
            </Row>)}
          </Board>
          <Board title="Sustained momentum" size={growth.length}
            description={`Four weekly medians. Start at ${count(p.min_baseline)}+ daily views, gain ${count(p.min_gain)}+ and rise in at least ${p.positive_steps} steps including the last.`}>
            {growth.map((m,i)=><Row key={m.snapshot_id} item={m} rank={i+1} value={percent(m.growth_pct)} label="growth">
              <p>Weekly medians in views per day</p>
              <p className="mt-1 font-semibold tabular-nums text-slate-900">{m.weekly_medians.map(count).join(' → ')}</p>
              <dl className="mt-3 flex flex-wrap gap-x-5 gap-y-2 tabular-nums">
                {[['Net gain',m.gain],['Latest change',m.latest_change],['Acceleration',m.acceleration]].map(([label,value])=>
                  <div key={label}><dt className="text-xs">{label}</dt><dd className="font-medium text-slate-800">{change(Number(value))} / day</dd></div>)}
              </dl>
            </Row>)}
          </Board>
        </div>}
      <p className="text-xs leading-5 text-slate-600">These discovery rankings use 28 days. Anomaly Detection separately requires 42 uninterrupted days.
        Acceleration is the latest change in median daily views minus the prior change. Explore opens the exact saved calendar.</p>
    </>}
    <p className="text-xs text-slate-500">{data.catalogue_version} · {data.method_version}</p>
  </>
}

function Board({title, description, size, children}: {title:string; description:string; size:number; children:ReactNode}) {
  return <section className="rounded-lg border border-slate-200 bg-white">
    <header className="p-5">
      <h2 className="text-lg font-semibold">{title}</h2>
      <p className="mt-1 text-xs leading-5 text-slate-600">{description}</p>
    </header>
    {size ? <ol className="divide-y divide-slate-200 border-t border-slate-200">{children}</ol> :
      <p className="border-t border-slate-200 p-5 text-sm text-slate-600">No evaluated articles in this view qualified for this ranking.</p>}
  </section>
}

function Row({item, rank, value, label, children}: {item:MonitoredArticle; rank:number; value:string; label:string; children:ReactNode}) {
  return <li className="flex gap-3 px-5 py-4">
    <span className="mt-1 text-xs tabular-nums text-slate-500">{String(rank).padStart(2,'0')}</span>
    <div className="min-w-0 grow space-y-2">
      <div className="flex flex-wrap justify-between gap-2">
        <div><h3 className="font-semibold">{item.title}</h3><p className="text-xs text-slate-500">{item.category}</p></div>
        <div><strong className="tabular-nums text-teal-800">{value}</strong><p className="text-xs text-slate-500">{label}</p></div>
      </div>
      <div className="text-sm leading-5 text-slate-600">{children}</div>
      <Link to={'/trend-explorer?dataset='+item.snapshot_id} className="inline-block text-sm font-medium text-teal-800 underline underline-offset-2"
        aria-label={'Explore '+item.title+' snapshot'}>Explore</Link>
    </div>
  </li>
}
