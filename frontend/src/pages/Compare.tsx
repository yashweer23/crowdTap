import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ArticlePicker } from '../components/ArticlePicker'
import { ComparisonResults } from '../components/ComparisonResults'
import { ErrorNotice } from '../components/ErrorNotice'
import { compareDatasets, createDataset } from '../services/api'
import type { Comparison, DateRange, SavedTopic } from '../types/api'

type Article = Pick<SavedTopic, 'id' | 'page_id' | 'canonical_title' | 'project'>
type Draft = { articles: Article[]; range: DateRange }
type Cache = Map<string, string>
const utcAgo = (days: number) => new Date(Date.now() - days * 86400000).toISOString().slice(0, 10)
const cacheKey = (article: Article, range: DateRange) => [article.project, article.page_id, range.start, range.end].join(':')
const message = (e: unknown) => e instanceof Error ? e.message : 'The request failed. Please try again.'

export function Compare() {
  const [params, setParams] = useSearchParams()
  const ids = params.get('datasets')
  const cache = useRef<Cache>(new Map())
  const last = useRef<Comparison | null>(null)
  const [draft, setDraft] = useState<Draft>({ articles: [], range: { start: utcAgo(60), end: utcAgo(1) } })
  function edit(result?: Comparison) {
    if (result) {
      const articles = result.topics.map(({source, snapshot_id}) => {
        const article = { id: source.topic_id, page_id: source.page_id, canonical_title: source.source_title, project: source.project }
        cache.current.set(cacheKey(article, result.requested_range), snapshot_id)
        return article
      })
      setDraft({ articles, range: result.requested_range })
    }
    setParams({})
  }
  return <>
    <p className="eyebrow">English Wikipedia</p><h1 className="page-title">Compare</h1>
    {ids === null ? <Builder draft={draft} setDraft={setDraft} cache={cache.current} onReady={result => {
      last.current = result
      setParams({ datasets: result.topics.map(t => t.snapshot_id).join(',') })
    }} /> : <SavedComparison key={ids} ids={ids} edit={edit}
      initial={last.current?.topics.map(t => t.snapshot_id).join(',') === ids ? last.current : null} />}
  </>
}

function SavedComparison({ ids, initial, edit }: { ids: string; initial: Comparison | null; edit: (r?: Comparison) => void }) {
  const [result, setResult] = useState(initial)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (initial) return
    const controller = new AbortController()
    setError('')
    const keys = ids.split(',')
    if (keys.length < 2 || keys.length > 5 || keys.some(k => !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(k))) {
      setError('This comparison link needs two to five valid snapshot IDs.')
      return
    }
    compareDatasets(keys, controller.signal).then(r => {
      if (!controller.signal.aborted) setResult(r)
    }).catch(e => { if (!controller.signal.aborted) setError(message(e)) })
    return () => controller.abort()
  }, [ids, initial, attempt])
  return <>
    <button className="button-secondary mt-4" onClick={() => edit(result ?? undefined)}>Edit selection</button>
    {result ? <ComparisonResults result={result} /> : error ? <ErrorNotice message={error} onRetry={() => setAttempt(n => n+1)} /> :
      <p role="status">Loading stored snapshots…</p>}
  </>
}

function Builder({draft, setDraft, cache, onReady}: {
  draft: Draft; setDraft: (draft: Draft) => void; cache: Cache; onReady: (r: Comparison) => void
}) {
  const {articles, range} = draft
  const [errors, setErrors] = useState<Record<string,string>>({})
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  function change(next: Draft) {
    active.current?.abort()
    setDraft(next)
    setNotice('')
    setBusy('')
    setErrors({})
  }
  function select(article: Article) {
    if (articles.some(a => a.page_id === article.page_id && a.project === article.project)) {
      setNotice(article.canonical_title + ' is already selected.')
      return
    }
    setNotice('')
    setDraft({...draft, articles: [...articles, article]})
  }
  async function prepare(only?: string) {
    if (active.current && !active.current.signal.aborted) return
    if (!range.start || !range.end || range.start > range.end || range.start < '2015-07-01' || range.end > utcAgo(1)) {
      setNotice('Choose an inclusive range between 2015-07-01 and yesterday UTC, with start on or before end.')
      return
    }
    const controller = new AbortController()
    active.current = controller
    setNotice('')
    try {
      for (const article of articles) {
        const key = cacheKey(article, range)
        if (cache.has(key) || (only && only !== article.id)) continue
        setBusy('Preparing ' + article.canonical_title + '…')
        try {
          const saved = await createDataset(article.id, range.start, range.end, controller.signal)
          if (controller.signal.aborted) return
          cache.set(key, saved.id)
          setErrors(previous => ({...previous, [article.id]: ''}))
        } catch (error) {
          if (controller.signal.aborted) return
          setErrors(previous => ({...previous, [article.id]: message(error)}))
        }
      }
      const ids = articles.map(a => cache.get(cacheKey(a, range)))
      if (ids.every((id): id is string => id !== undefined)) {
        setBusy('Comparing saved snapshots…')
        const result = await compareDatasets(ids, controller.signal)
        if (!controller.signal.aborted) onReady(result)
      }
    } catch (error) {
      if (!controller.signal.aborted) setNotice(message(error))
    } finally {
      if (!controller.signal.aborted) setBusy('')
      controller.abort()
    }
  }
  return <>
    <p className="mt-3 text-slate-600">Select two to five articles and a shared period.</p>
    {articles.length < 5 && !busy && <ArticlePicker onSelect={select} />}
    <ol className="my-5 divide-y divide-slate-200">{articles.map(a => <li key={a.id} className="py-3">
      <div className="flex items-center justify-between gap-2"><span>{a.canonical_title} {cache.has(cacheKey(a, range)) && <small>· Snapshot ready</small>}</span>
      <button className="button-secondary" disabled={!!busy} aria-label={'Remove ' + a.canonical_title}
        onClick={() => { setDraft({...draft, articles: articles.filter(other => other.id !== a.id)}); setNotice('') }}>Remove</button></div>
      {errors[a.id] && <ErrorNotice message={a.canonical_title + ' — ' + errors[a.id]} onRetry={busy ? undefined : () => void prepare(a.id)} />}
    </li>)}</ol>
    <fieldset disabled={!!busy} className="flex flex-wrap items-end gap-4">
      {(['start','end'] as const).map(k => <label key={k} className="text-sm capitalize">{k} date (UTC)
        <input type="date" className="mt-1 block rounded border p-2" value={range[k]} min="2015-07-01" max={utcAgo(1)}
          onChange={e => change({...draft, range: {...range, [k]: e.target.value}})} /></label>)}
      <button className="button-primary" disabled={articles.length < 2} onClick={() => void prepare()}>Compare topics</button>
    </fieldset>
    {busy && <p className="mt-3" role="status">{busy}</p>}
    {notice && <p className="mt-3 text-amber-900" role="alert">{notice}</p>}
  </>
}
