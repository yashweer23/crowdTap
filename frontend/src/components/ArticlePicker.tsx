import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ErrorNotice } from '../components/ErrorNotice'
import { ApiError, resolveTopic, searchTopics } from '../services/api'
import type { ArticleCandidate, SavedTopic, TopicSearchResponse } from '../types/api'

type Failure = { message: string; retry?: () => void }
export function ArticlePicker({ onSelect }: { onSelect: (topic: SavedTopic) => void }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<TopicSearchResponse | null>(null)
  const [busy, setBusy] = useState<'search' | 'resolve' | 'load' | null>(null)
  const [failure, setFailure] = useState<Failure | null>(null)
  const active = useRef<{ id: number; controller?: AbortController }>({ id: 0 })
  const input = useRef<HTMLInputElement>(null)

  function cancelRequest() {
    active.current.controller?.abort()
    active.current.id += 1
  }

  function beginRequest() {
    cancelRequest()
    const controller = new AbortController()
    active.current.controller = controller
    return { id: active.current.id, signal: controller.signal }
  }

  useEffect(() => cancelRequest, [])
  function messageFor(error: unknown) {
    return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
  }

  async function runSearch(value: string) {
    const trimmed = value.trim()
    const request = beginRequest()
    setFailure(null)
    setResults(null)
    setBusy(null)
    if (!trimmed || trimmed.length > 200) {
      setFailure({ message: 'Enter a topic between 1 and 200 characters.' })
      input.current?.focus()
      return
    }
    setQuery(trimmed)
    setBusy('search')
    try {
      const found = await searchTopics(trimmed, request.signal)
      if (request.id === active.current.id) setResults(found)
    } catch (error) {
      if (request.id === active.current.id) setFailure({ message: messageFor(error), retry: () => void runSearch(trimmed) })
    } finally {
      if (request.id === active.current.id) setBusy(null)
    }
  }

  async function selectArticle(candidate: ArticleCandidate, originalQuery: string) {
    const request = beginRequest()
    setFailure(null)
    setBusy('resolve')
    try {
      const saved = await resolveTopic(candidate.page_id, originalQuery, request.signal)
      if (request.id !== active.current.id) return
      onSelect(saved)
      setResults(null)
      setQuery('')
      input.current?.focus()
    } catch (error) {
      if (request.id !== active.current.id) return
      const canRetry = !(error instanceof ApiError) || error.status >= 500 || error.status === 0
      setFailure({ message: messageFor(error), retry: canRetry ? () => void selectArticle(candidate, originalQuery) : undefined })
    } finally {
      if (request.id === active.current.id) setBusy(null)
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void runSearch(query)
  }

  return <>
        <form onSubmit={submit} className="mt-8" aria-label="Search Wikipedia articles">
          <label htmlFor="topic-query" className="block text-sm font-medium">Search for a topic</label>
          <div className="mt-2 flex flex-col gap-3 sm:flex-row">
            <input ref={input} id="topic-query" type="search" value={query} onChange={event => setQuery(event.target.value)}
              maxLength={200} required placeholder="For example, Python" aria-describedby="search-help"
              className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-4 py-2.5 text-sm" />
            <button className="button-primary" type="submit">Search</button>
          </div>
          <p id="search-help" className="mt-2 text-xs leading-5 text-slate-500">Search runs only when you submit. Results are not saved until you select an article.</p>
        </form>
      <div role="status" aria-live="polite" aria-atomic="true" className="mt-5 text-sm text-slate-600">
        {busy === 'search' && 'Searching Wikipedia…'}
        {busy === 'resolve' && 'Resolving and saving the selected article…'}
        {!busy && results && `${results.candidates.length} matching articles for “${results.query}”.`}
      </div>
      {failure && <ErrorNotice message={failure.message} onRetry={failure.retry} />}

      {results && (
        <section className="mt-6" aria-labelledby="results-title" aria-busy={busy === 'resolve'}>
          <h2 id="results-title" className="text-lg font-semibold">Matching articles</h2>
          {results.candidates.length === 0
            ? <p className="mt-3 text-sm leading-6 text-slate-600">No matching articles were found. Try a more specific name or different spelling.</p>
            : <ul className="mt-3 divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
              {results.candidates.map(candidate => (
                <li key={candidate.page_id} className="p-5 sm:p-6">
                  <div className="flex flex-wrap items-center gap-3">
                    <h3 className="text-base font-semibold">{candidate.title}</h3>
                    {candidate.is_disambiguation && <span className="phase-tag">Disambiguation page</span>}
                  </div>
                  <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">{candidate.description || 'No description is available. Open Wikipedia to review this article.'}</p>
                  <div className="mt-4 flex flex-wrap items-center gap-4">
                    <a className="text-sm text-teal-800 underline underline-offset-4" href={candidate.article_url} target="_blank" rel="noopener noreferrer">Read on Wikipedia<span className="sr-only">: {candidate.title} (opens in a new tab)</span></a>
                    {!candidate.is_disambiguation && <button className="button-secondary" disabled={busy === 'resolve'} onClick={() => void selectArticle(candidate, results.query)}>Select article<span className="sr-only">: {candidate.title}</span></button>}
                  </div>
                  {candidate.is_disambiguation && <p className="mt-3 text-xs text-slate-500">This page lists multiple meanings. Choose a specific article, or refine your search.</p>}
                </li>
              ))}
            </ul>}
          <p className="mt-4 text-xs text-slate-500">Article excerpts from Wikipedia; links lead to the source and its attribution history.</p>
        </section>
      )}
  </>
}
