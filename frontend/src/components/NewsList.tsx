import type { NewsArticle } from '../types/api'

export function NewsList({articles}: {articles: NewsArticle[]}) {
  if (!articles.length) return null
  return <ol className="mt-4 divide-y divide-slate-200 border-t border-slate-200">
    {articles.map((a,i) => <li key={a.url} className="flex gap-3 py-4">
      <span className="text-sm tabular-nums text-slate-500">{i+1}.</span>
      <div className="min-w-0 space-y-1 break-words">
        <a href={a.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-teal-800 underline underline-offset-2">{a.headline}</a>
        <p className="text-xs text-slate-600">{a.domain} · {a.timestamp_label} <time dateTime={a.seen_at}>{a.seen_at.slice(0,19).replace('T',' ')}</time></p>
        <p className="text-sm">{a.reason}</p>
      </div>
    </li>)}
  </ol>
}
