import { SaveReport } from './SaveReport'
import { useMemo, useState } from 'react'
import type { Data } from 'plotly.js'
import type { Comparison } from '../types/api'
import { LineChart } from './LineChart'

const colors = ['#0f766e', '#7c3aed', '#b45309', '#2563eb', '#be185d']
const axes = {absolute: 'Daily pageviews', indexed: 'Index (baseline = 100)', share: 'Share of selected articles’ pageviews (%)'}
const number = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 2 })
const signed = (n: number) => (n > 0 ? '+' : '') + number(n)
const displayRank = (rank: number, all: (number | null)[]) =>
  '#' + rank + (all.filter(n => n === rank).length > 1 ? ' (tie)' : '')
const cell = 'px-3 py-2 align-top border-b border-slate-200'
const details = 'mt-1 block text-xs font-normal text-slate-600'

export function ComparisonResults({result}: {result: Comparison}) {
  const [mode, setMode] = useState<keyof typeof axes>('absolute')
  const [correlation, setCorrelation] = useState<'levels' | 'changes'>('levels')
  const { topics, dates } = result
  const traces = useMemo<Data[]>(() => topics.flatMap((t, i) => {
    if (mode === 'indexed' && t.baseline_reason) return []
    const title = t.source.source_title.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    return [{type: 'scatter', mode: 'lines+markers', name: title, connectgaps: false,
      x: dates, y: t[mode], line: { color: colors[i], width: 2 }, marker: { size: 3 },
      hovertemplate: '%{x|%Y-%m-%d}<br>%{y:,.2f}<extra>%{fullData.name}</extra>'}]
  }), [topics, dates, mode])
  const hasValues = topics.some(t => t[mode].some(v => v !== null))
  return <section className="mt-6 space-y-5">
    <p className="text-sm text-slate-600">{dates[0]} to {dates[dates.length-1]} UTC · {topics.length} articles</p>
    <SaveReport ids={topics.map(t=>t.snapshot_id)} articles={topics.map(t=>t.source.source_title)} dates={result.requested_range} comparison={{mode,correlation}} />
    <div role="group" aria-label="Chart mode" className="flex flex-wrap gap-2">
      {(['absolute','indexed','share'] as const).map(k => <button key={k} aria-pressed={mode === k}
        className={(mode === k ? 'button-primary' : 'button-secondary') + ' capitalize'} onClick={() => setMode(k)}>{k}</button>)}
    </div>
    {mode === 'indexed' && <div className="text-sm"><p>Baseline: {result.baseline_range.start} to {result.baseline_range.end} UTC. An index of 150 is 50% above the article’s baseline mean.</p>
      {topics.filter(t => t.baseline_reason).map(t => <p key={t.snapshot_id}>{t.source.source_title}: {t.baseline_reason}</p>)}</div>}
    {mode === 'share' && <p className="text-sm">Shares require every article to be observed and the combined count to be positive. {result.share_reasons.filter(Boolean).length} dates have unavailable shares.</p>}
    {hasValues ? <LineChart key={mode} traces={traces} axis={axes[mode]} title={axes[mode]} description="Gaps indicate unavailable values." /> :
      <p role="status">No values are available for this chart mode.</p>}
    <h2 className="text-lg font-semibold">Totals and growth</h2>
    <p className="text-sm">Compared days: {result.compared_days} of {dates.length}. Totals use those shared dates. Growth ranks include only articles with an available percentage for that window. {result.total_reason}</p>
    <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr>
      {['Article / coverage', 'Shared-date total', '7-day growth / change', '30-day growth / change'].map(label => <th className={cell} key={label}>{label}</th>)}
    </tr></thead><tbody>{topics.map((t, i) => <tr key={t.snapshot_id}>
      <th className={cell} scope="row"><a style={{color: colors[i]}} href={t.source.article_url} target="_blank" rel="noreferrer">{t.source.source_title}</a>
        <small className={details}>{t.quality.observed_count}/{dates.length} observed · {t.quality.freshness}</small></th>
      <td className={cell}>{t.total === null ? 'Unavailable' : number(t.total)}
        {t.total_rank !== null && <small className={details}>{displayRank(t.total_rank, topics.map(x => x.total_rank))}</small>}</td>
      {t.growth.map((g, j) => <td className={cell} key={g.window_days}>
        {g.percentage_change === null ? 'Unavailable' : signed(g.percentage_change) + '%'} · {g.absolute_change === null ? 'Unavailable' : signed(g.absolute_change) + ' views'}
        <small className={details}>{g.rank !== null && displayRank(g.rank, topics.map(x => x.growth[j].rank))}{g.reason?.message}</small></td>)}
    </tr>)}</tbody></table></div>
    <div className="flex flex-wrap items-center gap-4"><h2 className="text-lg font-semibold">Pearson correlation</h2>
      <label className="text-sm">Paired series <select className="rounded border p-2" value={correlation} onChange={e => setCorrelation(e.target.value as typeof correlation)}>
        <option value="levels">Daily pageview levels</option><option value="changes">Day-to-day changes</option></select></label></div>
    <div className="overflow-x-auto"><table className="w-full text-left text-sm"><caption className="text-left">Pearson correlation of {correlation === 'levels' ? 'daily pageview levels' : 'consecutive-day changes'}</caption>
      <thead><tr><th className={cell}>Article</th>{topics.map(t => <th className={cell} key={t.snapshot_id}>{t.source.source_title}</th>)}</tr></thead><tbody>
      {result.correlations[correlation].map((row,i) => <tr key={i}><th className={cell} scope="row">{topics[i].source.source_title}</th>
        {row.map((pair,j) => <td className={cell} key={j}>{pair.value === null ? 'Unavailable' : number(pair.value)}
          <small className={details}>{pair.paired_days} paired days. {pair.reason}</small></td>)}</tr>)}</tbody></table></div>
    <details><summary className="cursor-pointer text-sm font-medium">Source warnings and snapshots</summary>
      <p className="mt-2 text-xs">{result.method_version}</p>
      {topics.map(t => <div className="mt-3 text-sm" key={t.snapshot_id}><strong>{t.source.source_title}</strong>
        <p className="break-all text-xs">Snapshot {t.snapshot_id} · SHA-256 {t.content_hash}</p>
        {t.warnings.map((w,i) => <p className="mt-1" key={i}>{w.message}</p>)}</div>)}</details>
  </section>
}
