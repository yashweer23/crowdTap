export interface ReadyResponse {
  status: 'ready'
  database: 'connected'
}

export interface ErrorResponse {
  error: { code: string; message: string }
}

export type ReadinessState =
  | { state: 'loading' }
  | { state: 'ready' }
  | { state: 'unavailable'; message: string }

export interface ArticleCandidate {
  page_id: number
  title: string
  article_url: string
  description: string | null
  is_disambiguation: boolean
}

export interface TopicSearchResponse {
  query: string
  candidates: ArticleCandidate[]
}

export interface ResolutionContext {
  original_query: string
  selected_page_id: number
  selected_title: string
  canonical_title: string
  redirected: boolean
}

export interface SavedTopic {
  id: string
  project: 'en.wikipedia'
  page_id: number
  canonical_title: string
  article_url: string
  description: string | null
  created_at: string
  updated_at: string
  resolution: ResolutionContext
}

export interface DateRange { start: string; end: string }

export interface PageviewsResponse {
  source: {
    topic_id: string; page_id: number; project: 'en.wikipedia'; source_title: string
    article_url: string; access: 'all-access'; agent: 'user'; granularity: 'daily'
  }
  requested_range: DateRange
  available_range: DateRange | null
  observations: { date: string; views: number; retrieved_at: string; stale: boolean; origin: 'cache' | 'upstream' }[]
  observation_count: number
  requested_days: number
  missing_ranges: DateRange[]
  coverage: 'complete' | 'partial' | 'empty'
  status: 'complete' | 'partial' | 'empty'
  freshness: 'fresh' | 'stale' | 'unavailable'
  origin: 'cache' | 'upstream' | 'both' | 'none'
  retrieval: {
    requested_at: string; completed_at: string; upstream_requests: number
    fetched_ranges: DateRange[]; failed_ranges: DateRange[]; deferred_ranges: DateRange[]; unavailable_ranges: DateRange[]
    cache_observations: number; upstream_observations: number; next_retry_at: string | null
  }
  warnings: { code: string; message: string; ranges: DateRange[] }[]
}

export interface DatasetSnapshot {
  id: string
  created_at: string
  content_hash: string
  policy_version: string
  payload: {
    policy_version: string
    content_hash: string
    source: PageviewsResponse['source'] & { description: string | null }
    requested_range: DateRange
    observations: { date: string; views: number | null; missing: boolean }[]
    quality: {
      status: 'complete' | 'partial' | 'empty'
      requested_start: string; requested_end: string
      first_observed_date: string | null; last_observed_date: string | null
      expected_count: number; observed_count: number; missing_count: number
      missing_ranges: DateRange[]; coverage_percentage: number; coverage_denominator: string
      longest_observed_segment: (DateRange & { count: number }) | null
      all_zero: boolean | null; constant: boolean | null
      retrieval_status: 'complete' | 'partial' | 'empty'
      freshness: 'fresh' | 'stale' | 'unavailable'
    }
    readiness: {
      observation_preview: { available: boolean; reasons: { code: string; message: string }[] }
      complete_daily_series: { available: boolean; reasons: { code: string; message: string }[] }
      usable_contiguous_coverage: (DateRange & { count: number })[]
      limitations: { code: string; message: string }[]
      scope: string
    }
    warnings: PageviewsResponse['warnings']
    provenance: {
      retrieval: PageviewsResponse['retrieval']
      freshness: string; retrieval_status: string; origin: string
      observations: PageviewsResponse['observations']
    }
  }
}

export interface ExplorerResult {
  snapshot_id: string
  content_hash: string
  analytics_version: string
  policy_version: string
  source: DatasetSnapshot['payload']['source']
  requested_range: DateRange
  quality: DatasetSnapshot['payload']['quality']
  metrics: {
    observed_days: number; requested_days: number
    total_observed_views: number | null; mean_observed_daily_views: number | null
    median_observed_daily_views: number | null; peak_views: number | null
    peak_date: string | null; tied_peak_count: number | null; daily_variability: number | null
    availability_reason: { code: string; message: string } | null
  }
  series: {
    date: string; views: number | null
    moving_average_7: number | null; moving_average_30: number | null
    moving_average_7_reason: string | null; moving_average_30_reason: string | null
  }[]
  growth: {
    window_days: number; current_range: DateRange; previous_range: DateRange
    available: boolean; current_total: number | null; previous_total: number | null
    absolute_change: number | null; percentage_change: number | null
    reason: { code: string; message: string } | null
  }[]
  moving_average_availability: Record<string, string>
  warnings: DatasetSnapshot['payload']['warnings']
}

export interface ComparedTopic {
  snapshot_id: string
  content_hash: string
  source: DatasetSnapshot['payload']['source']
  quality: DatasetSnapshot['payload']['quality']
  warnings: PageviewsResponse['warnings']
  total: number | null
  total_rank: number | null
  baseline_reason: string | null
  absolute: (number | null)[]
  indexed: (number | null)[]
  share: (number | null)[]
  growth: (ExplorerResult['growth'][number] & {rank: number | null})[]
}

interface Correlation { value: number | null; paired_days: number; reason: string | null }
export interface Comparison {
  method_version: string
  requested_range: DateRange
  baseline_range: DateRange
  dates: string[]
  compared_days: number
  total_reason: string | null
  share_reasons: (string | null)[]
  topics: ComparedTopic[]
  correlations: Record<'levels' | 'changes', Correlation[][]>
}

type Direction = 'spike' | 'drop'
type DetectionRule = 'robust_mad' | 'absolute_relative_fallback'
export interface AnomalyDay {
  date: string; actual: number | null; expected: number | null
  trend: number | null; seasonal: number | null; residual: number | null
  robust_score: number | null; direction: Direction | null; detection_rule: DetectionRule | null
}
export interface AnomalyEvent extends DateRange {
  duration: number; direction: Direction; representative_date: string
  actual: number; expected: number; difference: number; percentage_difference: number | null
  detection_rule: DetectionRule
}
export interface AnomalyResult {
  snapshot_id: string; content_hash: string; method_version: string; retrospective: boolean
  source: DatasetSnapshot['payload']['source']; requested_range: DateRange
  settings: { period: number; min_run_days: number; min_deviation_views: number; score_threshold: number; fallback_fraction: number }
  status: 'insufficient_history' | 'events_detected' | 'no_events'
  eligible_days: number; observed_days: number
  weekday_profile: { weekday: string; count: number; median: number | null }[]
  days: AnomalyDay[]; events: AnomalyEvent[]
  quality: DatasetSnapshot['payload']['quality']; warnings: PageviewsResponse['warnings']
}

interface FittedPeriod extends DateRange { observed_days: number }
export interface ChangeFinding {
  date: string
  change_type: 'level_shift' | 'trend_change' | 'ambiguous'
  fitted_model: 'level_shift' | 'trend_change'
  direction: 'up' | 'down'
  before: FittedPeriod
  after: FittedPeriod
  level?: {before: number; after: number; difference: number; absolute_difference: number; percentage: number | null; percentage_reason: string | null}
  trend?: {before: number; after: number; difference: number}
  explanation: string
}
export interface ChangeResult extends Pick<AnomalyResult, 'source' | 'snapshot_id' | 'content_hash' | 'requested_range' | 'warnings' | 'quality' | 'observed_days' | 'eligible_days' | 'method_version' | 'retrospective'> {
  settings: {min_segment: number; min_run: number}
  days: {date: string; actual: number | null; baseline: number | null; unavailable_reason: string | null}[]
  findings: ChangeFinding[]
  status: 'insufficient_history' | 'no_changes' | 'changes_detected'
}

export type ForecastModel = 'last_value_naive' | 'weekly_seasonal_naive' | 'ets' | 'sarima' | 'prophet' | 'xgboost'
export type Horizon = 7 | 30 | 60 | 90
export type Level = '80' | '95'
export interface PointPrediction {
  date: string
  lead: number
  prediction: number
  bounds: Record<Level, {lower: number; upper: number}> | null
  interval_reason: string | null
  calibration_count: number | null
}
export interface ScoredPrediction extends PointPrediction { actual: number; error: number }
export interface BandScore {
  covered: number; denominator: number; targets: number
  coverage: number | null; mean_width: number | null
}
export interface Accuracy {
  origins: number; predictions: number; scaled_predictions: number
  mae: number | null; rmse: number | null; mase: number | null
  reason: string | null; mase_reason: string | null
  intervals: Record<Level, BandScore>
  lead_groups: {start: number; end: number; intervals: Record<Level, BandScore>}[]
}
export interface ModelForecast<P extends PointPrediction> {
  model: ForecastModel; points: P[]; reason: string | null
  interval_method: string; training_days: number
}
export interface EvaluationWindow extends DateRange {
  origin: string; scale: { value: number | null; pairs: number; reason: string | null }
  models: Record<ForecastModel, ModelForecast<ScoredPrediction> & { scores: Accuracy }>
}
export interface ForecastResult {
  advanced: boolean
  settings: { simplicity_order: ForecastModel[] }
  selection_costs: Record<ForecastModel, {fit_ms: number; prediction_ms: number; failures: number}>
  advanced_comparison: {
    reference: ForecastModel | null; advanced: ForecastModel | null
    mae_change: number | null; percent_change: number | null; reason: string | null
  } | null
  method_version: string; snapshot_id: string; content_hash: string; horizon: Horizon; origin_cap: number
  source: DatasetSnapshot['payload']['source']; requested_range: DateRange
  quality: DatasetSnapshot['payload']['quality']; warnings: PageviewsResponse['warnings']
  history: { date: string; actual: number | null }[]
  selection: {
    selected_model: ForecastModel; status: 'winner' | 'default'; shared_origins: number
    runner_up: ForecastModel | null; runner_up_mae: number | null
    reason: string; excluded: Partial<Record<ForecastModel,string>>
  }
  forward: {
    origin: string; primary_model: ForecastModel | null; reason: string | null
    models: Record<ForecastModel, ModelForecast<PointPrediction>>
  }
  backtest: {
    eligible_origins: number; scored_origins: number; skipped_count: number; windows: EvaluationWindow[]
    skipped: (DateRange & { origin: string; reason: string })[]; scores: Record<ForecastModel, Accuracy>
  }
  holdout: EvaluationWindow | null; holdout_reason: string | null
}

interface LifecycleFinding {label: string; summary: string; start?: string; end?: string}
export interface ReferenceWindow extends DateRange {
  median: number | null; usable_days: number; future_days: number; missing_dates: string[]; before_snapshot_days: number
}
type SpikeEvent = Pick<AnomalyEvent,'start'|'end'|'direction'>
export interface LifecycleResult {
  snapshot_id: string; content_hash: string; method_version: string
  source: DatasetSnapshot['payload']['source']; quality: DatasetSnapshot['payload']['quality']
  requested_range: DateRange; warnings: PageviewsResponse['warnings']; retrospective: boolean
  thresholds: {min_run_days:number; direction_steps:number; min_week_step:number; weeks:number;
    minimum_percentage_base:number; reference_days:number; minimum_peak_excess:number; temporary_max_abs_ratio:number;
    retained_min_ratio:number; return_absolute_tolerance:number; relative_change:number; absolute_change:number;
    min_seasonal_range:number; seasonal_noise_multiple:number}
  baseline: LifecycleFinding & {weeks?: (DateRange & {median:number})[]; percentage?: number | null; percentage_reason?:string | null;
    change?:number; effect_threshold?:number; up_steps?:number; down_steps?:number; change_points?:ChangeFinding[]}
  seasonality: LifecycleFinding & {seasonal_range?:number; residual_mad?:number; observed_days?:number}
  spike: LifecycleFinding & ({event:null} | {event:SpikeEvent; before:ReferenceWindow; after:ReferenceWindow;
    peak:number; peak_date:string; uplift:number | null; ratio:number | null; ratio_reason:string | null; overlaps:SpikeEvent[]})
  days:{date:string; actual:number | null; adjusted:number | null}[]
}

export interface DecayEvent extends DateRange {
  peak_date:string; peak:number; excess:number | null
  reference: ReferenceWindow; overlap: SpikeEvent | null
  window_end:string; end_reason:string; followup:number; sample_count:number
}
export interface DecayResult {
  snapshot_id:string; content_hash:string; method_version:string
  source:DatasetSnapshot['payload']['source']; requested_range:DateRange
  quality:DatasetSnapshot['payload']['quality']; warnings:PageviewsResponse['warnings']
  events:DecayEvent[]; selected:DecayEvent | null
  crossing:{threshold:number | null; elapsed_days:number | null; date:string | null; reason:string | null} | null
  fit:{status:string; reason:string | null; amplitude:number | null; rate:number | null; half_life:number | null
    lower:number | null; upper:number | null; interval_reason:string | null; rmse:number | null} | null
  days:{date:string; adjusted:number | null; fitted:number | null}[]
}

export interface RecentDataset { id: string; title: string; dates: DateRange }
export interface NewsEvent extends DateRange { peak_date: string; views: number; window: DateRange }
export interface NewsEvents extends Pick<AnomalyResult,'snapshot_id'|'source'|'requested_range'|'status'> {
  events: NewsEvent[]; suggestion: string
}
export interface NewsArticle {
  headline: string; url: string; domain: string; seen_at: string; timestamp_label: string; reason: string
}
export interface Investigation {
  id: string; snapshot_id: string; event: NewsEvent; query: string; provider: string
  limit: number; retrieved_at: string | null; method_version: string
  outcome: 'matches'|'empty'|'unsupported'|'unverified'; message: string
  examined: number; retained: number; articles: NewsArticle[]
}

export interface MonitoredArticle {
  title: string; category: string; page_id: number; project: string; snapshot_id: string
}
export interface DiscoverySpike extends MonitoredArticle {
  peak_date: string; observed: number; expected: number; excess: number; uplift_pct: number
}
export interface DiscoveryMomentum extends MonitoredArticle {
  weekly_medians: number[]; growth_pct: number; gain: number; latest_change: number; acceleration: number
}
export interface MonitoredStatus {
  title: string; category: string; status: 'evaluated'|'failed'|'duplicate'
  reason?: string; observed_days?: number; comparable_days?: number
}
interface CatalogueSummary {
  catalogue_version: string; size: number; categories: Record<string, number>
  expected_cutoff: string; stale: boolean
}
export interface DiscoveryRun extends CatalogueSummary {
  state: 'failed'|'published'; period: DateRange; refreshed_at: string; evaluated: number; partial: boolean
  last_failure: {cutoff: string; finished_at: string; topics: MonitoredStatus[]} | null
  method_version: string; topics: MonitoredStatus[]; spikes: DiscoverySpike[]; momentum: DiscoveryMomentum[]
  policy: {min_baseline: number; min_excess: number; min_gain: number; positive_steps: number}
}
export type DiscoveryFeed = DiscoveryRun | (CatalogueSummary & {state: 'pending'})

export type ShapeMethod = 'euclidean' | 'dtw'
export interface ShapeWindow extends DateRange {
  snapshot_id: string; content_hash: string; captured_at: string; title: string
  project: string; page_id: number; values: number[]; z: number[]
}
export interface ShapeMatch extends ShapeWindow {
  distance: number; alignment: [number,number][]; available: number
  follow_up: {date: string; views: number|null; missing: boolean; outside_snapshot: boolean}[]
}
export interface ShapeResult {
  id: string; created_at: string; method_version: string; method: ShapeMethod; length: number
  requested_range: DateRange; query: ShapeWindow; matches: ShapeMatch[]; reason: string|null
  policy: {lookback:number; max_articles:number; snapshots_per_article:number; max_matches:number
    min_sd:number; min_relative_sd:number; band:number; follow_days:number; max_overlap_days:number}
  scope: DateRange & {catalogue_version:string; catalogue_size:number; resolved:number; self_excluded:boolean
    snapshots:number; omitted_snapshots:number; articles:number; examined:number; gaps:number
    duplicates:number; flat:number; eligible:number; history_start:string|null; history_end:string|null}
}
