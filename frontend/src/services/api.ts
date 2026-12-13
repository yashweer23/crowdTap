import type { ShapeResult, ShapeMethod } from '../types/api'
import type { DiscoveryFeed } from '../types/api'
import type { RecentDataset, NewsEvents, Investigation } from '../types/api'
import type { ReportStatus, ReportDetail, SaveSettings } from "../types/reports"
import type { ErrorResponse, ReadyResponse, SavedTopic, TopicSearchResponse, PageviewsResponse, DatasetSnapshot, ExplorerResult, Comparison, AnomalyResult, ChangeResult, ForecastResult, Horizon, LifecycleResult, DecayResult } from '../types/api'

function isApiError(value: unknown): value is ErrorResponse {
  if (typeof value !== 'object' || value === null || !('error' in value)) return false
  const error = value.error
  return typeof error === 'object' && error !== null
    && 'code' in error && typeof error.code === 'string'
    && 'message' in error && typeof error.message === 'string'
}

export async function getReadiness(signal: AbortSignal): Promise<ReadyResponse> {
  const response = await fetch('/api/v1/health/ready', {
    signal,
    headers: { Accept: 'application/json' },
    cache: 'no-store',
  })
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    throw new Error(isApiError(data) ? data.error.message : 'The API could not be reached.')
  }
  if (typeof data !== 'object' || data === null
    || !('status' in data) || data.status !== 'ready'
    || !('database' in data) || data.database !== 'connected') {
    throw new Error('The API returned an unexpected response.')
  }
  return { status: data.status, database: data.database }
}

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

async function apiRequest<T>(path: string, signal: AbortSignal, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, {
      method: body === undefined ? 'GET' : 'POST',
      signal: AbortSignal.any([signal, AbortSignal.timeout(60_000)]),
      headers: { Accept: 'application/json', ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: 'no-store',
    })
  } catch (error) {
    if (signal.aborted) throw error
    throw new ApiError(0, 'network_error', 'The request could not be completed. Check the connection and try again.')
  }
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(response.status, isApiError(data) ? data.error.code : 'request_failed',
      isApiError(data) ? data.error.message : 'The API is unavailable. Please try again.')
  }
  if (typeof data !== 'object' || data === null) {
    throw new ApiError(502, 'invalid_response', 'The API returned an unexpected response. Please try again.')
  }
  return data as T
}

export function searchTopics(query: string, signal: AbortSignal) {
  return apiRequest<TopicSearchResponse>(`/topics/search?${new URLSearchParams({ q: query })}`, signal)
}

export function resolveTopic(pageId: number, originalQuery: string, signal: AbortSignal) {
  return apiRequest<SavedTopic>('/topics/resolve', signal, { page_id: pageId, original_query: originalQuery })
}

export function loadTopic(id: string, signal: AbortSignal) {
  return apiRequest<SavedTopic>(`/topics/${encodeURIComponent(id)}`, signal)
}

export function loadPageviews(id: string, start: string, end: string, signal: AbortSignal) {
  return apiRequest<PageviewsResponse>(`/topics/${encodeURIComponent(id)}/pageviews?${new URLSearchParams({ start, end })}`, signal)
}


export function createDataset(id: string, start: string, end: string, signal: AbortSignal) {
  return apiRequest<DatasetSnapshot>(`/topics/${encodeURIComponent(id)}/datasets`, signal, { start, end })
}

export function loadDataset(id: string, signal: AbortSignal) {
  return apiRequest<DatasetSnapshot>(`/datasets/${encodeURIComponent(id)}`, signal)
}

export function loadExplorer(id: string, signal: AbortSignal) {
  return apiRequest<ExplorerResult>(`/datasets/${encodeURIComponent(id)}/explorer`, signal)
}

export function compareDatasets(ids: string[], signal: AbortSignal) {
  return apiRequest<Comparison>('/comparisons', signal, { snapshot_ids: ids })
}

export function loadAnomalies(id: string, signal: AbortSignal) {
  return apiRequest<AnomalyResult>(`/datasets/${encodeURIComponent(id)}/anomalies`, signal)
}

export function loadChangePoints(id: string, signal: AbortSignal) {
  return apiRequest<ChangeResult>(`/datasets/${encodeURIComponent(id)}/change-points`, signal)
}

export function loadForecast(id: string, horizon: Horizon, advanced: boolean, signal: AbortSignal) {
  return apiRequest<ForecastResult>(`/datasets/${encodeURIComponent(id)}/forecasting?horizon=${horizon}&advanced=${advanced}`, signal)
}

export function loadLifecycle(id: string, signal: AbortSignal) {
  return apiRequest<LifecycleResult>(`/datasets/${encodeURIComponent(id)}/lifecycle`, signal)
}

export function loadDecay(id:string, eventStart:string | null, signal:AbortSignal) {
  const query = eventStart === null ? '' : '?' + new URLSearchParams({event_start:eventStart})
  return apiRequest<DecayResult>(`/datasets/${encodeURIComponent(id)}/decay${query}`, signal)
}

export function queueReport(settings: SaveSettings, action: string, signal: AbortSignal) {
  return apiRequest<ReportStatus>('/reports', signal, {...settings, action_id: action})
}

export function recentReports(completed: boolean, signal: AbortSignal) {
  return apiRequest<{reports: ReportStatus[]}>('/reports?completed='+completed+'&limit='+(completed ? 5 : 30), signal)
}

export function readReport(id: string, signal: AbortSignal) {
  return apiRequest<ReportDetail>('/reports/'+encodeURIComponent(id), signal)
}

export function retryReport(id: string, signal: AbortSignal) {
  return apiRequest<ReportStatus>('/reports/'+encodeURIComponent(id)+'/retry', signal, {})
}

export function recentDatasets(signal: AbortSignal) {
  return apiRequest<{datasets: RecentDataset[]}>('/datasets', signal)
}
export function loadSpikes(id: string, signal: AbortSignal) {
  return apiRequest<NewsEvents>('/datasets/'+encodeURIComponent(id)+'/news-events', signal)
}
export function investigate(id: string, event_start: string, query: string, signal: AbortSignal) {
  return apiRequest<Investigation>('/datasets/'+encodeURIComponent(id)+'/investigations', signal, {event_start, query})
}

export function loadDiscovery(signal: AbortSignal) {
  return apiRequest<DiscoveryFeed>('/discovery', signal)
}

export function findSimilar(id:string, end:string, length:number, method:ShapeMethod, signal:AbortSignal) {
  return apiRequest<ShapeResult>('/datasets/'+encodeURIComponent(id)+'/similarity', signal, {end,length,method})
}
export function loadSimilarity(id:string, signal:AbortSignal) {
  return apiRequest<ShapeResult>('/similarity/'+encodeURIComponent(id), signal)
}
