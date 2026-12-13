import { useMemo } from 'react'
import type { Data } from 'plotly.js'
import type { EvaluationWindow, ForecastModel, ForecastResult, Level, PointPrediction } from '../types/api'
import { LineChart } from './LineChart'

export type Bands = 'both' | 'none' | Level
export const modelNames = {
  last_value_naive: 'Last-value naive',
  weekly_seasonal_naive: 'Weekly seasonal naive',
  ets: 'ETS',
  sarima: 'SARIMA',
  prophet: 'Prophet',
  xgboost: 'XGBoost',
}

function bandTraces(points: PointPrediction[], level: Level): Data[] {
  const traces: Data[] = []
  // Start a fresh filled pair after each unavailable lead.
  let start = 0
  while (start < points.length) {
    if (!points[start].bounds) {
      start++
      continue
    }
    let end = start + 1
    while (end < points.length && points[end].bounds) end++
    const run = points.slice(start, end)
    const group = level + '% interval'
    const color = level === '80' ? 'rgba(13,148,136,0.24)' : 'rgba(59,130,246,0.14)'
    const showLegend = traces.length === 0
    for (const side of ['lower', 'upper'] as const) {
      traces.push({
        type: 'scatter', mode: run.length === 1 ? 'markers' : 'lines', name: group, legendgroup: group,
        x: run.map(p => p.date), y: run.map(p => p.bounds![level][side]), connectgaps: false,
        fill: side === 'upper' ? 'tonexty' : 'none', fillcolor: color, line: {color, width: 1},
        showlegend: side === 'upper' && showLegend,
        hovertemplate: level + '% ' + side + ' · %{y:,.2f}<extra></extra>',
      })
    }
    start = end
  }
  return traces
}

interface Props {
  data: ForecastResult
  model: ForecastModel
  bands: Bands
  window?: EvaluationWindow
}

export function ForecastChart({data, model, bands, window}: Props) {
  const {origin, models} = window ?? data.forward
  const output = models[model]
  const points = output.points
  const traces = useMemo(() => {
    const series: Data[] = []
    for (const level of ['95','80'] as const) {
      if (bands === 'both' || bands === level) series.push(...bandTraces(points, level))
    }
    const history = data.history.filter(r => r.date <= origin).slice(-Math.max(30, data.horizon))
    series.push({
      type: 'scatter', name: 'Training observations', mode: 'lines+markers',
      x: history.map(p => p.date), y: history.map(p => p.actual),
      line: {color: '#64748b'}, marker: {size: 3}, connectgaps: false,
    })
    if (window) {
      const actuals = window.models[model].points
      series.push({
        type: 'scatter', name: 'Actual', mode: 'lines+markers', x: actuals.map(p => p.date),
        y: actuals.map(p => p.actual), line: {color: '#1d4ed8'}, marker: {size: 4}, connectgaps: false,
      })
    }
    series.push({
      type: 'scatter', name: modelNames[model], mode: 'lines+markers',
      x: points.map(p => p.date), y: points.map(p => p.prediction),
      line: {color: '#0f766e', width: 2, dash: 'dash'}, marker: {size: 4},
    })
    return series
  }, [points, bands, data, window, model, origin])

  if (output.reason) return <p className="mt-3 text-sm text-amber-900">{modelNames[model]} · {output.reason}</p>
  const missing = points.filter(p => !p.bounds)
  return <>
    <LineChart key={[origin,model,bands].join(':')} traces={traces} title={window ? 'Historical predictions and actuals' : 'Forward forecast'}
      axis="Daily pageviews" cutoffDate={origin}
      description={'Training ends on ' + origin + ' UTC.' + (bands !== 'none' && points.length > missing.length ? ' Shaded bands show nominal prediction intervals.' : '')}
      context={<p className="mt-2 text-sm text-slate-600">{modelNames[model]} · {output.interval_method}</p>} />
    {missing.length > 0 && <p className="mt-2 text-sm text-amber-900">
      Bands unavailable for {missing.length} of {points.length} days. {missing[0].interval_reason}
    </p>}
  </>
}
