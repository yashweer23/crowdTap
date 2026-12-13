import { useMemo, useState } from 'react'
import type { Data } from 'plotly.js'
import type { ChangeFinding, ChangeResult } from '../types/api'
import { LineChart } from './LineChart'

const names = {level_shift: 'Level shift', trend_change: 'Trend change', ambiguous: 'Uncertain type'}
const number = (n: number) => n.toLocaleString(undefined, {maximumFractionDigits: 2})
const signed = (n: number) => (n > 0 ? '+' : '') + number(n)
const cell = 'border-b border-slate-200 px-3 py-2 text-left'

function Evidence({finding: f}: {finding: ChangeFinding}) {
  return <section role="status" className="space-y-2 rounded border p-4 text-sm">
    <h3 className="font-semibold">{names[f.change_type]} · {f.date} (estimated)</h3>
    <p>{f.explanation}</p>
    {(['before','after'] as const).map(side => <p key={side}><span className="capitalize">{side}</span>: {f[side].start} to {f[side].end} · {f[side].observed_days} observed days</p>)}
    {f.level && <p>Fitted step: {signed(f.level.difference)} daily views · {f.level.percentage === null ? f.level.percentage_reason : signed(f.level.percentage) + '%'}</p>}
    {f.trend && <p>Slope difference: {signed(f.trend.difference)} daily pageviews gained or lost per day.</p>}
  </section>
}

export function ChangePoints({data}: {data: ChangeResult}) {
  const [date, select] = useState('')
  const selected = data.findings.find(f => f.date === date)
  const traces = useMemo<Data[]>(() => {
    const dates = data.days.map(d => d.date)
    const baseline = new Map(data.days.map(d => [d.date, d.baseline]))
    return [
      {type:'scatter', mode:'lines+markers', name:'Daily observations', x:dates, y:data.days.map(d => d.actual),
        connectgaps:false, line:{color:'#64748b'}, marker:{size:3}},
      {type:'scatter', mode:'lines', name:'Seasonally adjusted fitted baseline', x:dates, y:data.days.map(d => d.baseline),
        connectgaps:false, line:{color:'#0f766e', width:2}},
      {type:'scatter', mode:'markers', name:'Estimated change date', x:data.findings.map(f => f.date),
        y:data.findings.map(f => baseline.get(f.date) ?? null), customdata:data.findings.map(f => f.date),
        marker:{symbol:'diamond', size:data.findings.map(f => f.date === date ? 16 : 11), color:'#b45309'}},
    ]
  }, [data, date])
  return <section className="mt-5 space-y-4">
    <h2 className="text-xl font-semibold">{data.source.source_title}</h2>
    <p className="text-sm">{data.requested_range.start} to {data.requested_range.end} UTC · {data.quality.status} coverage · {data.quality.freshness} at capture</p>
    <p><strong>{data.eligible_days} of {data.observed_days} observed days eligible.</strong> Each fitted run needs {data.settings.min_run} uninterrupted days.</p>
    <p className="text-sm text-slate-600">Dates are estimated retrospectively. A possible change needs {data.settings.min_segment} observed days on each side. A recent shift with fewer follow-up days cannot yet be assessed.</p>
    {data.observed_days > 0 && <LineChart traces={traces} onMarkerSelect={select} title="Daily attention and estimated changes"
      axis="Daily pageviews" description="The fitted baseline excludes weekly seasonality. Select a diamond to inspect the estimated boundary." />}
    {data.status === 'insufficient_history' && <p>Insufficient uninterrupted history.</p>}
    {data.status === 'no_changes' && <p>No sustained change detected.</p>}
    {data.findings.length > 0 && <div className="overflow-x-auto"><table className="w-full text-sm">
      <caption className="text-left font-semibold">Estimated changes</caption>
      <thead><tr>{['First day of new segment','Change','Direction'].map(key => <th key={key} className={cell}>{key}</th>)}</tr></thead>
      <tbody>{data.findings.map(f => <tr key={f.date} className={'cursor-pointer ' + (f.date === date ? 'bg-teal-50' : '')} onClick={() => select(f.date)}>
        <th scope="row" className={cell}><button className="text-teal-800 underline" aria-pressed={f.date === date} onClick={() => select(f.date)}>{f.date}</button></th>
        <td className={cell}>{names[f.change_type]}</td><td className={cell}>{f.direction}</td></tr>)}</tbody></table></div>}
    {selected && <Evidence finding={selected} />}
    {data.warnings.map((w,i) => <p className="text-sm text-slate-600" key={i}>{w.message}</p>)}
    <small>{data.method_version}</small>
  </section>
}
