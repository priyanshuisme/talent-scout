/**
 * Types mirroring the FastAPI backend exactly:
 * backend/app/api.py (request/response bodies, SSE events) and backend/app/models.py / stats.py.
 */

// ---------------------------------------------------------------- requests (api.py)
export type WorkMode = 'remote' | 'onsite' | 'hybrid'

/** POST /runs body (StartRun): either raw_request or structured fields. */
export interface StartRunBody {
  raw_request?: string
  role?: string
  location?: string
  seniority?: string
  work_mode?: WorkMode
  currency?: string
  user_id?: string
}

/** POST /runs/{id}/resume body (ResumeRun). */
export interface ResumeBody {
  answers?: Record<string, string> | string[] | string
  approved?: boolean // false at the plan pause = reject (the run ends)
  plan?: Partial<SearchPlan>
  cancel?: boolean // either pause: stop the run
}

export interface StartRunResponse {
  thread_id: string
  stream_url: string
  status_url: string
}

// ---------------------------------------------------------------- models.py
export interface HiringRequest {
  role: string
  location: string
  seniority: string | null
  work_mode: WorkMode | null
  currency: string | null
  country: string | null
  currency_source: 'explicit' | 'remembered' | 'location' | null
}

export interface ClarifyingQuestion {
  id: string
  question: string
  why: string
  options: string[]
}

export interface SearchPlan {
  title_variants: string[]
  location: string
  country: string | null
  date_range_days: number // 7..365
  target_postings: number // 10..600
  pages_per_search: number // 1..2
  rationale: string
}

export type Confidence = 'High' | 'Medium' | 'Low'
export type OutlookLabel = 'Favourable' | 'Competitive' | 'Hard to fill'

export interface Insight {
  text: string
  confidence: Confidence
  n_postings: number
  topic: string // demand | compensation | skills | employers | recency | data
}

export interface Recommendations {
  job_title: string
  salary_band: string | null
  salary_band_basis: string
  top_skills: string[]
  top_skills_basis?: string // evidence threshold; absent in older briefs
}

export interface HiringOutlook {
  label: OutlookLabel
  reason: string
  confidence?: Confidence // absent in briefs generated before this field existed
}

export interface QA {
  round: number
  question: string
  answer: string
  vague: boolean
}

export interface RunNotes {
  questions_asked: string[]
  answers_given: QA[]
  postings_analysed: number
  postings_fetched: number
  duplicates_removed: number
  assumptions: string[]
  warnings: string[]
  data_sources: Record<string, number>
  demo_data?: boolean // synthetic fixture postings were analysed (live API unavailable); absent in older briefs
  live_api_calls: number
  broaden_retries: number
  retries_exhausted: boolean
  plan_edited_by_user: boolean
  analysis_batches: number
  llm_fallbacks: string[]
}

// ---------------------------------------------------------------- stats.py (inside brief.evidence)
export interface HistogramBucket {
  lo: number
  hi: number
  count: number
}

export interface SalaryStats {
  currency: string
  period: string
  n_postings: number
  n_disclosed: number
  disclosure_share: number
  median: number | null
  p25: number | null
  p75: number | null
  min: number | null
  max: number | null
  n_period_inferred: number
  n_converted: number
  n_hourly_or_monthly: number
  n_excluded: number
  fx_date: string
  histogram: HistogramBucket[]
}

export interface RecencyStats {
  n_with_date: number
  last_7_days: number
  last_30_days: number
  older_than_30_days: number
  share_last_30_days: number | null
  median_age_days: number | null
  newest: string | null
  oldest: string | null
  age_buckets: { label: string; count: number }[]
}

export interface MarketStats {
  n_fetched: number
  n_duplicates_removed: number
  n_unique: number
  n_relevant: number
  distinct_employers: number
  top_employers: [string, number][] // Python tuples serialise as arrays
  top5_employer_share: number | null
  top5_employer_count: number
  n_with_company: number
  recency: RecencyStats
  salary: SalaryStats
  top_skills: [string, number][]
  n_postings_with_skills: number
  sources: Record<string, number>
  n_interns_excluded_from_pay?: number
  market_total?: number | null // job board's own match count
  est_market_openings?: number | null // market_total x relevant share
}

export interface Fact {
  id: string
  topic: string
  statement: string
  n: number
  confidence: Confidence
}

export interface MarketBrief {
  role: string
  location: string
  generated_at: string
  summary: string
  insights: Insight[]
  recommendations: Recommendations
  hiring_outlook: HiringOutlook
  run_notes: RunNotes
  evidence: {
    stats?: MarketStats
    outlook_signals?: string[]
    plan?: SearchPlan
    facts?: Fact[]
  }
}

// ---------------------------------------------------------------- pauses (interrupt payloads)
export interface ClarifyPause {
  type: 'clarify'
  round: number
  max_rounds: number
  reason: string
  questions: ClarifyingQuestion[]
}

export interface PlanPause {
  type: 'approve_plan'
  plan: SearchPlan
  limits: { max_title_variants: number; max_pages_per_search: number }
}

export type Pause = ClarifyPause | PlanPause

// ---------------------------------------------------------------- SSE events (api.py RunRecord.emit)
export type NodeName =
  | 'intake'
  | 'check_clarity'
  | 'clarify'
  | 'plan_search'
  | 'approve_plan'
  | 'fetch_postings'
  | 'broaden_search'
  | 'analyse_batch'
  | 'merge_analysis'
  | 'write_brief'

interface BaseEvent {
  seq: number
  ts: number
}
export interface StatusEvent extends BaseEvent {
  type: 'status'
  status: 'started' | 'resumed' | 'cancelling'
  nodes?: NodeName[]
  pause_type?: Pause['type']
}
export interface NodeEvent extends BaseEvent {
  type: 'node'
  node: NodeName
  label: string
  data: Record<string, unknown>
}
export interface PauseEvent extends BaseEvent {
  type: 'pause'
  pause: Pause
}
export interface DoneEvent extends BaseEvent {
  type: 'done'
  outlook: HiringOutlook | null
}
export interface ErrorEvent extends BaseEvent {
  type: 'error'
  message: string
}
export interface CancelledEvent extends BaseEvent {
  type: 'cancelled'
  message: string
}
export type RunEvent = StatusEvent | NodeEvent | PauseEvent | DoneEvent | ErrorEvent | CancelledEvent

// ---------------------------------------------------------------- GET /runs/{id}
export interface RunSnapshot {
  thread_id: string
  status: 'running' | 'paused' | 'done' | 'cancelled' | 'error'
  next: string[]
  pause: Pause | null
  request: HiringRequest | null
  plan: SearchPlan | null
  qa_history: { round: number; question_id: string; question: string; answer: string; vague: boolean }[]
  counts: { unique_postings: number; relevant: number; broaden_retries: number; live_calls_used: number }
  brief: MarketBrief | null
  brief_markdown: string | null
  events: RunEvent[]
  error: string | null
}

// ---------------------------------------------------------------- misc endpoints
export interface Health {
  ok: boolean
  jobs_sources: string[]
  live_api: boolean
  checkpointer: string
}

export interface Budget {
  date: string
  calls: number
  by_scope: Record<string, number>
  exhausted: string[]
  cap: number
  remaining: number
}
