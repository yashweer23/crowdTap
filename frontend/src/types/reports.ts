import type { Investigation, DatasetSnapshot, DateRange, ForecastModel, Horizon } from './api'

export const sectionNames = {
  explorer: 'Explorer summary', anomalies: 'Spikes and drops', change_points: 'Change points',
  lifecycle: 'Trend lifecycle', decay: 'Attention decay', forecasting: 'Forecasting', comparison: 'Comparison', news: 'Event Intelligence', similarity: 'Historical patterns',
} as const
export type Section = keyof typeof sectionNames
export type Extra = Exclude<Section, 'explorer' | 'comparison' | 'news' | 'similarity'>
export type Inspection = 'auto' | ForecastModel
export interface CompareSettings { mode: 'absolute' | 'indexed' | 'share'; correlation: 'levels' | 'changes' }
export interface SaveSettings {
  similarity_id?: string; investigation_id?: string; snapshot_ids: string[]; title: string | null; sections: Extra[]
  event_start: string | null; forecast: {horizon: Horizon; inspected_model: Inspection; advanced?: boolean} | null
  comparison: CompareSettings | null
}
export interface ReportStatus {
  id: string; title: string; type: 'single' | 'comparison'; created_at: string; articles: string[]
  requested_range: DateRange; included: Section[]; state: 'queued' | 'running' | 'completed' | 'failed'
  stage: string; error: string | null
}
export interface FrozenReport {
  id: string; title: string; format_version: string; synthetic_demo: boolean; created_at: string
  settings: SaveSettings; snapshots: DatasetSnapshot[]; included: Section[]
  findings: {section: Section; text: string}[]
  sections: Record<Exclude<Section,'news'|'similarity'>, ReportSection> & {similarity?: ReportSection & {result:{id:string}}; news?: ReportSection & {result: Investigation}}
}
interface ReportSection {
  status: 'not_requested' | 'limited' | 'available'; method_version?: string; evidence?: string[]
}
export interface ReportDetail extends ReportStatus { report: FrozenReport | null }

