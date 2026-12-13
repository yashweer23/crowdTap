import { useMemo } from 'react'
import type { Data } from 'plotly.js'
import type { ExplorerResult } from '../types/api'
import { LineChart } from './LineChart'

export function ExplorerChart({ result }: { result: ExplorerResult }) {
  const traces = useMemo(() => {
    const dates = result.series.map(row => row.date)
    const trace = (name: string, key: 'views' | 'moving_average_7' | 'moving_average_30', color: string): Data => ({
      type: 'scatter', mode: key === 'views' ? 'lines+markers' : 'lines', name,
      x: dates, y: result.series.map(row => row[key]), connectgaps: false,
      line: { color, width: key === 'views' ? 1.5 : 2 }, marker: { size: 3 },
      hovertemplate: '%{x|%Y-%m-%d}<br>%{y:,.2f}<extra>%{fullData.name}</extra>',
    })
    return [trace('Daily pageviews', 'views', '#64748b'),
          trace('7-day trailing average', 'moving_average_7', '#0f766e'),
          trace('30-day trailing average', 'moving_average_30', '#7c3aed')]
  }, [result])
  return <LineChart traces={traces} axis="Daily pageviews" title="Historical daily pageviews"
    description="Averages require every day in the trailing window. Missing days and warm-up periods remain gaps."
    context={<p className="mt-2 text-xs leading-5 text-slate-500">
        <a href={result.source.article_url} target="_blank" rel="noopener noreferrer" className="text-teal-800 underline underline-offset-4">{result.source.source_title}</a>
        {' · '}{result.requested_range.start} to {result.requested_range.end}{' · '}
        {result.quality.observed_count}/{result.quality.expected_count} days observed ({result.quality.coverage_percentage}% coverage).
      </p>} />
}
