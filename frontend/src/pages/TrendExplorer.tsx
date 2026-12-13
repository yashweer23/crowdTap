import { ArticlePicker } from '../components/ArticlePicker'
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { DatasetPanel } from '../components/DatasetPanel'
import { PageviewPanel } from '../components/PageviewPanel'
import { ErrorNotice } from '../components/ErrorNotice'
import { ApiError, loadTopic } from '../services/api'
import type { SavedTopic } from '../types/api'

type Failure = { message: string; retry?: () => void }
const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

export function TrendExplorer() {
  const [params, setParams] = useSearchParams()
  const topicId = params.get('topic')
  const datasetId = params.get('dataset')
  const [topic, setTopic] = useState<SavedTopic | null>(null)
  const [busy, setBusy] = useState<'search' | 'resolve' | 'load' | null>(null)
  const [failure, setFailure] = useState<Failure | null>(null)
  const [reload, setReload] = useState(0)
  const active = useRef<{ id: number; controller?: AbortController }>({ id: 0 })
  const selectedHeading = useRef<HTMLHeadingElement>(null)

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

  useEffect(() => {
    const request = beginRequest()
    setFailure(null)
    setTopic(null)
    setBusy(null)
    if (datasetId !== null) return cancelRequest
    if (topicId !== null) {
      if (!uuidPattern.test(topicId)) {
        setFailure({ message: 'This topic link is invalid. Choose another topic to start a new search.' })
      } else {
        setBusy('load')
        loadTopic(topicId, request.signal).then(saved => {
          if (request.id !== active.current.id) return
          setTopic(saved)
        }).catch((error: unknown) => {
          if (request.id !== active.current.id) return
          if (error instanceof ApiError && error.status === 404) {
            setFailure({ message: 'This saved topic could not be found. Choose another topic to search again.' })
          } else {
            setFailure({ message: error instanceof Error ? error.message : 'Could not load the selected topic.', retry: () => setReload(value => value + 1) })
          }
        }).finally(() => { if (request.id === active.current.id) setBusy(null) })
      }
    }
    return cancelRequest
  }, [topicId, reload, datasetId])

  useEffect(() => { if (topic) selectedHeading.current?.focus() }, [topic])

  function changeTopic() {
    cancelRequest()
    setTopic(null)
    setFailure(null)
    setBusy(null)
    setParams({})
  }

  return (
    <>
      <p className="eyebrow">English Wikipedia</p>
      <h1 className="page-title">Trend Explorer</h1>
      <p className="mt-3 max-w-2xl text-base leading-7 text-slate-600">Find a topic and choose the article you mean. Review the descriptions before selecting—similar names can refer to very different subjects.</p>

      {datasetId !== null ? <DatasetPanel key={datasetId} datasetId={datasetId} /> : <>
      {topicId === null ? (
        <ArticlePicker onSelect={saved => setParams({ topic: saved.id })} />
      ) : <button className="button-secondary mt-6" onClick={changeTopic}>Change topic</button>}

      <div role="status" aria-live="polite" aria-atomic="true" className="mt-5 text-sm text-slate-600">
        {busy === 'load' && 'Loading your saved topic…'}
      </div>
      {failure && <ErrorNotice message={failure.message} onRetry={failure.retry} />}

      {topic && topic.id === topicId && (
        <section className="mt-6 rounded-lg border border-slate-200 bg-white p-6" aria-labelledby="selected-topic">
          <span className="phase-tag">Selected topic</span>
          <h2 ref={selectedHeading} tabIndex={-1} id="selected-topic" className="mt-4 text-2xl font-semibold tracking-tight">{topic.canonical_title}</h2>
          <p className="mt-3 text-sm leading-6 text-slate-600">{topic.description || 'No description is available for this article.'}</p>
          <p className="mt-3 text-xs text-slate-500">English Wikipedia · Page ID {topic.page_id}</p>
          <a className="mt-4 inline-block text-sm font-medium text-teal-800 underline underline-offset-4" href={topic.article_url} target="_blank" rel="noopener noreferrer">Read article on Wikipedia (opens in a new tab)</a>
          {topic.resolution.redirected && <p className="mt-4 text-sm text-slate-600">Wikipedia redirected “{topic.resolution.selected_title}” to “{topic.resolution.canonical_title}”.</p>}
          <p className="mt-3 text-xs text-slate-500">Selected from the search “{topic.resolution.original_query}”.</p>
          <PageviewPanel key={`${topic.id}:${topic.canonical_title}`} topicId={topic.id} />
        </section>
      )}

      </>}
    </>
  )
}
