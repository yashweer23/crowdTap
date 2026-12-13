import { SaveReport } from '../components/SaveReport'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ErrorNotice } from '../components/ErrorNotice'
import { ForecastChart, modelNames, type Bands } from '../components/ForecastChart'
import { loadForecast } from '../services/api'
import type { Accuracy, BandScore, EvaluationWindow, ForecastModel, ForecastResult, Horizon, Level, PointPrediction } from '../types/api'

const horizons: Horizon[] = [7, 30, 60, 90]
const levels: Level[] = ['80','95']
const fmt = (n: number | null) => n === null ? 'Unavailable' : n.toLocaleString(undefined, {maximumFractionDigits: 3})
const cell = 'border-b border-slate-200 px-3 py-2 text-left align-top'

export function Forecasting() {
  const [params, setParams] = useSearchParams()
  const id = params.get('dataset')
  const advanced = params.get('advanced') === 'true'
  const raw = params.get('horizon') ?? '30'
  const horizon = horizons.find(h => String(h) === raw)
  const valid = id && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)
  return <>
    <p className="eyebrow">Saved dataset analysis</p><h1 className="page-title">Forecasting</h1>
    {valid ? <>
      <div className="mt-5 flex flex-wrap items-center gap-4"><Link className="text-sm text-teal-800 underline" to={'/trend-explorer?dataset='+id}>Back to saved dataset</Link>
        <label>Forecast horizon <select className="rounded border p-2" value={horizon ?? ''} onChange={e => setParams({dataset:id, horizon:e.target.value, advanced:String(advanced)})}>
          {!horizon && <option value="" disabled>Select horizon</option>}
          {horizons.map(h => <option key={h} value={h}>{h} days</option>)}</select></label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={advanced}
          onChange={e => setParams({dataset:id, horizon:raw, advanced:String(e.target.checked)})} />
          Include Prophet and XGBoost</label></div>
      {horizon ? <Loader key={[id,horizon,advanced].join(':')} id={id} advanced={advanced} horizon={horizon} /> : <p role="alert">Choose a supported horizon.</p>}
    </> : <div className="mt-5"><p>{id ? 'This dataset link is invalid.' : 'Prepare a dataset in Trend Explorer, then choose View forecasting.'}</p>
      <Link className="button-primary mt-4 inline-flex" to="/trend-explorer">Open Trend Explorer</Link></div>}
  </>
}

function Loader({id, horizon, advanced}: {id: string; horizon: Horizon; advanced: boolean}) {
  const [result, setResult] = useState<ForecastResult | null>(null)
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const request = new AbortController()
    setError('')
    loadForecast(id, horizon, advanced, request.signal).then(data => {
      if (!request.signal.aborted) setResult(data)
    }).catch(e => { if (!request.signal.aborted) setError(e instanceof Error ? e.message : 'Forecast unavailable.') })
    return () => request.abort()
  }, [id, horizon, advanced, attempt])
  return result ? <ForecastView data={result} /> : error ? <ErrorNotice message={error} onRetry={() => retry(n => n+1)} /> :
    <p className="mt-4" role="status">Fitting models and scoring historical forecasts…</p>
}

function Coverage({score}: {score: BandScore}) {
  return score.coverage === null ? <>Unavailable (0 issued)</> :
    <>{fmt(100 * score.coverage)}% ({score.covered}/{score.denominator})</>
}

function IntervalSummary({scores}: {scores: Accuracy}) {
  if (!scores.predictions) return null
  return <div className="mt-3 overflow-x-auto">
    <table className="w-full text-sm tabular-nums">
      <caption className="mb-2 text-left text-xs text-slate-600">
        Observed coverage counts hits among issued intervals. Mean widths are in pageviews.
      </caption>
      <thead><tr>{['Lead days','Targets','80% coverage','80% width','95% coverage','95% width'].map(h =>
        <th className={cell} key={h}>{h}</th>)}</tr></thead>
      <tbody>{[{label:'All', intervals:scores.intervals}, ...scores.lead_groups.map(g =>
        ({label:g.start+'–'+g.end, intervals:g.intervals}))].map(row => <tr key={row.label}>
          <th scope="row" className={cell}>{row.label}</th>
          <td className={cell}>{row.intervals['80'].targets}</td>
          {levels.flatMap(level => [
            <td className={cell} key={level}><Coverage score={row.intervals[level]} /></td>,
            <td className={cell} key={level+'width'}>{fmt(row.intervals[level].mean_width)}</td>,
          ])}
        </tr>)}</tbody>
    </table>
  </div>
}

function Comparison({data}: {data: ForecastResult}) {
  const b = data.backtest
  const delta = data.advanced_comparison
  return <section className="space-y-3 border-t border-slate-200 pt-5">
    <h3 className="text-lg font-semibold">Selection windows</h3>
    <p className="text-sm text-slate-600">{b.scored_origins} of {b.eligible_origins} eligible origins used · {b.skipped_count} skipped blocks.
      {' '}MAE and RMSE are in pageviews. MASE uses the weekly training scale.
      Fit and prediction times include calibration and first-use imports across selection windows only.</p>
    {delta && <p className="text-sm font-medium text-teal-900">
      {delta.reference && delta.advanced && <>Best advanced MAE minus best original MAE
        {' '}({modelNames[delta.advanced]} vs {modelNames[delta.reference]}) · {fmt(delta.mae_change)} views
        {delta.percent_change !== null && <> ({fmt(delta.percent_change)}%)</>}. Lower is better. </>}
      {delta.reason}</p>}
    <div className="overflow-x-auto"><table className="w-full text-sm tabular-nums">
      <thead><tr>{['Model','Folds scored','Failed','Fit ms','Predict ms','MAE','RMSE','MASE','Scaled / scored days','Observed 80%','Observed 95%'].map(h =>
        <th className={cell} key={h}>{h}</th>)}</tr></thead>
      <tbody>{data.settings.simplicity_order.map(m => {
        const s = b.scores[m]
        const cost = data.selection_costs[m]
        const selected = m === data.selection.selected_model
        return <tr key={m} className={selected ? 'bg-teal-50' : ''}>
          <th scope="row" className={cell}>{modelNames[m]}
            {selected && <small className="block font-medium capitalize text-teal-800">{data.selection.status}</small>}</th>
          <td className={cell}>{s.origins}/{b.scored_origins}</td>
          <td className={cell}>{cost.failures}</td>
          <td className={cell}>{fmt(cost.fit_ms)}</td><td className={cell}>{fmt(cost.prediction_ms)}</td>
          {s.reason ? <td colSpan={6} className={cell}>{s.reason}</td> : <>
            <td className={cell}>{fmt(s.mae)}</td><td className={cell}>{fmt(s.rmse)}</td>
            <td className={cell}>{fmt(s.mase)} {s.mase_reason}</td>
            <td className={cell}>{s.scaled_predictions}/{s.predictions}</td>
            {levels.map(level => <td className={cell} key={level}><Coverage score={s.intervals[level]} /></td>)}
          </>}
        </tr>
      })}</tbody>
    </table></div>
    {b.skipped.length > 0 && <details><summary className="cursor-pointer text-sm">Skipped windows ({b.skipped.length})</summary>
      <ul className="mt-2 space-y-1 text-sm">{b.skipped.map(s => <li key={s.start}>{s.start} to {s.end} · {s.reason}</li>)}</ul></details>}
  </section>
}

function AccuracyDetails({window, model}: {window: EvaluationWindow; model: ForecastModel}) {
  const {scores, reason} = window.models[model]
  return <div className="mt-2 text-sm">
    <p>{modelNames[model]} · {window.start} to {window.end} UTC · cutoff {window.origin}</p>
    {reason ? <p className="mt-2 text-amber-900">{reason}</p> : <>
      <p className="mt-2 tabular-nums">MAE <strong>{fmt(scores.mae)}</strong> views · RMSE <strong>{fmt(scores.rmse)}</strong> views · MASE <strong>{fmt(scores.mase)}</strong> {scores.mase_reason}</p>
      <IntervalSummary scores={scores} />
    </>}
  </div>
}

function limits(point: PointPrediction, level: Level) {
  const band = point.bounds?.[level]
  return band ? fmt(band.lower) + ' – ' + fmt(band.upper) : 'Unavailable'
}

function OriginInspector({data, model, bands}: {data: ForecastResult; model: ForecastModel; bands: Bands}) {
  const options = [...data.backtest.windows, ...(data.holdout ? [data.holdout] : [])]
  const [chosen, setChosen] = useState(options.at(-1)?.origin)
  const w = options.find(o => o.origin === chosen)
  if (!w) return null
  const output = w.models[model]
  return <section className="space-y-3 border-t border-slate-200 pt-5">
    <h3 className="text-lg font-semibold">Inspect a historical forecast</h3>
    <label className="block text-sm">Training cutoff <select className="rounded border bg-white p-2" value={chosen} onChange={e => setChosen(e.target.value)}>
      {options.map(o => <option key={o.origin} value={o.origin}>{o.origin} · {o === data.holdout ? 'Holdout' : 'Selection'}</option>)}</select></label>
    <p className="text-sm">Inspecting {modelNames[model]}. Weekly scale: {fmt(w.scale.value)} views from {w.scale.pairs} pairs.</p>
    <ForecastChart data={data} model={model} bands={bands} window={w} />
    {output.points.length > 0 && <>
      {w !== data.holdout && <AccuracyDetails window={w} model={model} />}
      <details><summary className="cursor-pointer text-sm">Daily prediction evidence</summary>
        <div className="overflow-x-auto"><table className="w-full text-sm tabular-nums">
          <thead><tr>{['Target UTC','Lead','Prediction','Actual','Actual − prediction','80% band','95% band'].map(h =>
            <th key={h} className={cell}>{h}</th>)}</tr></thead>
          <tbody>{output.points.map(p => <tr key={p.date}>
            <th scope="row" className={cell}>{p.date}</th>
            <td className={cell}>{p.lead}</td><td className={cell}>{fmt(p.prediction)}</td>
            <td className={cell}>{fmt(p.actual)}</td><td className={cell}>{fmt(p.error)}</td>
            {p.bounds ? levels.map(level => <td key={level} className={cell}>{limits(p,level)}</td>) :
              <td className={cell} colSpan={2}>{p.interval_reason}</td>}
          </tr>)}</tbody>
        </table></div>
      </details>
    </>}
  </section>
}

function ForecastView({data}: {data: ForecastResult}) {
  const [inspection, setInspection] = useState<'auto' | ForecastModel>('auto')
  const [bands, setBands] = useState<Bands>('both')
  const {selection, forward, backtest, holdout} = data
  const historicalModel = inspection === 'auto' ? selection.selected_model : inspection
  const forwardModel = inspection === 'auto' ? forward.primary_model : inspection
  const selectionScore = backtest.scores[historicalModel]
  return <section className="mt-6 min-w-0 space-y-6">
    <header>
      <h2 className="text-xl font-semibold">{data.source.source_title}</h2>
      <p className="mt-1 text-sm text-slate-600">{data.requested_range.start} to {data.requested_range.end} UTC · {data.quality.status} coverage · {data.quality.freshness} at capture</p>
    </header>
    <SaveReport key={inspection} ids={[data.snapshot_id]} articles={[data.source.source_title]} dates={data.requested_range} section="forecasting" horizon={data.horizon} model={inspection} advanced={data.advanced} />
    <div className="rounded-lg border border-slate-200 bg-white p-5">
      <p className="eyebrow">Automatic {selection.status === 'default' ? 'default' : 'selection'}</p>
      <h3 className="mt-1 text-lg font-semibold text-teal-900">{modelNames[selection.selected_model]}</h3>
      <p className="mt-1 text-sm">{selection.reason}</p>
      {selection.runner_up && <p className="mt-1 text-sm text-slate-600">Runner-up: {modelNames[selection.runner_up]} · MAE {fmt(selection.runner_up_mae)} views</p>}
      {forward.reason && <p className="mt-2 text-sm text-amber-900">{forward.reason}</p>}
    </div>
    <div className="flex flex-wrap gap-4 text-sm">
      <label>Inspect model <select className="rounded border bg-white p-2" value={inspection} onChange={e => setInspection(e.target.value as typeof inspection)}>
        <option value="auto">Auto</option>
        {data.settings.simplicity_order.map(m => <option key={m} value={m}>{modelNames[m]}</option>)}
      </select></label>
      <label>Nominal prediction bands <select className="rounded border bg-white p-2" value={bands} onChange={e => setBands(e.target.value as Bands)}>
        <option value="both">80% and 95%</option><option value="80">80%</option>
        <option value="95">95%</option><option value="none">Off</option>
      </select></label>
    </div>
    {forwardModel && <ForecastChart data={data} model={forwardModel} bands={bands} />}
    <Comparison data={data} />
    {selectionScore.predictions > 0 && <section>
      <h4 className="font-semibold">Selection intervals · {modelNames[historicalModel]}</h4>
      <IntervalSummary scores={selectionScore} />
    </section>}
    <section className="border-t border-slate-200 pt-5">
      <h3 className="text-lg font-semibold">Reserved holdout</h3>
      <p className="text-sm text-slate-600">Scored after the automatic choice was fixed.</p>
      {holdout ? <AccuracyDetails window={holdout} model={historicalModel} /> : <p>{data.holdout_reason}</p>}
    </section>
    <OriginInspector data={data} model={historicalModel} bands={bands} />
    <details><summary className="cursor-pointer text-sm">Snapshot and source warnings</summary>
      <p className="mt-2 break-all text-xs">{data.method_version} · {data.snapshot_id} · SHA-256 {data.content_hash}</p>
      {data.warnings.map((warn,i) => <p key={i} className="mt-2 text-sm">{warn.message}</p>)}
    </details>
  </section>
}
