import { useEffect, useRef, useState } from 'react'
import type { Data, Layout, PlotlyHTMLElement } from 'plotly.js'
import { ErrorNotice } from './ErrorNotice'

interface Props {
  traces: Data[]; title: string; axis: string; description: string
  onMarkerSelect?: (key: string) => void
  regions?: {start:string; end:string; color:string}[]
  cutoffDate?: string
  numericAxis?: string
  context?: React.ReactNode
}

export function LineChart({ traces, title, axis, description, context, onMarkerSelect, cutoffDate, regions, numericAxis }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const plot = useRef<typeof import('plotly.js') | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const node = container.current!
    let active = true
    let resize: ResizeObserver | undefined
    let plotly: typeof import('plotly.js') | undefined
    setFailure(null)
    setLoading(true)
    async function renderChart() {
      try {
        plotly = (await import('plotly.js-basic-dist-min')).default
        if (!active) return
        plot.current = plotly
        const layout: Partial<Layout> = {
          autosize: true, height: 390, margin: { l: 64, r: 20, t: 24, b: 100 },
          paper_bgcolor: '#ffffff', plot_bgcolor: '#ffffff',
          font: { family: 'Segoe UI, system-ui, sans-serif', color: '#475569', size: 12 },
          xaxis: numericAxis ? {type: 'linear', title: {text: numericAxis}, showgrid: false, tickmode: 'auto', tick0: 1, dtick: 1} : { type: 'date', title: { text: 'Date (UTC)' }, showgrid: false },
          yaxis: { title: { text: axis }, rangemode: 'tozero', gridcolor: '#e2e8f0', zerolinecolor: '#cbd5e1' },
          legend: { orientation: 'h', x: 0, y: -0.23 }, hovermode: 'x unified', dragmode: 'zoom',
        }
        if (cutoffDate) {
          layout.shapes = [{type: 'line', xref: 'x', x0: cutoffDate, x1: cutoffDate,
            yref: 'paper', y0: 0, y1: 1, line: {color: '#334155', width: 1.5, dash: 'dot'}}]
          layout.annotations = [{x: cutoffDate, xref: 'x', y: 1, yref: 'paper',
            text: 'Training cutoff', showarrow: false, yanchor: 'bottom'}]
        }
        if (regions) {
          layout.shapes = [...(layout.shapes ?? []), ...regions.map(r => ({
            type: 'rect' as const, xref: 'x' as const, yref: 'paper' as const,
            x0: r.start, x1: r.end, y0: 0, y1: 1, fillcolor: r.color, opacity: 0.12,
            line: {width: 0}, layer: 'below' as const,
          }))]
        }
        const graph = await plotly.newPlot(node, traces, layout, {
          responsive: true, displaylogo: false, displayModeBar: true, scrollZoom: false,
          modeBarButtonsToRemove: ['toImage', 'select2d', 'lasso2d'],
        })
        if (!active) { plotly.purge(node); return }
        if (onMarkerSelect) {
          (graph as PlotlyHTMLElement).on('plotly_click', event => {
            const marker = event.points.find(point => typeof point.customdata === 'string')
            if (typeof marker?.customdata === 'string') onMarkerSelect(marker.customdata)
          })
        }
        resize = new ResizeObserver(() => {
          if (active && node.clientWidth > 0) void plotly?.Plots.resize(node)
        })
        resize.observe(node)
        setLoading(false)
      } catch {
        if (active) { setFailure('The chart could not be loaded. Your snapshot and metrics are still available.'); setLoading(false) }
      }
    }
    void renderChart()
    return () => {
      active = false
      resize?.disconnect()
      plotly?.purge(node)
      plot.current = null
    }
  }, [traces, axis, attempt, onMarkerSelect, cutoffDate, regions, numericAxis])

  return (
    <div className="mt-6 min-w-0">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h4 className="text-base font-semibold">{title}</h4>
        <button className="button-secondary" disabled={loading || !!failure} onClick={() => {
          if (container.current && plot.current) void plot.current.relayout(container.current, { 'xaxis.autorange': true, 'yaxis.autorange': true })
        }}>Reset zoom</button>
      </div>
      {context}
      {loading && <p role="status" className="mt-4 text-sm text-slate-600">Loading chart…</p>}
      {failure && <ErrorNotice message={failure} onRetry={() => setAttempt(value => value + 1)} />}
      <div ref={container} className="min-h-[390px] w-full" role="img" aria-label={description} />
      <p className="mt-2 text-xs leading-5 text-slate-500">Select legend labels to toggle lines. Drag to zoom; use Reset zoom to restore the view. {description}</p>
    </div>
  )
}
