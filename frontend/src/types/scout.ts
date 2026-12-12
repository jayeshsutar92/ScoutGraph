export type ConfidenceLevel = 'High' | 'Medium' | 'Low'

export type HiringOutlookStatus = 'Favourable' | 'Competitive' | 'Hard to fill'

export interface BriefInsight {
  finding: string
  confidence: ConfidenceLevel
  posting_count: number
}

export interface BriefRecommendations {
  suggested_title: string
  salary_band: string
  top_skills: string[]
}

export interface HiringOutlook {
  status: HiringOutlookStatus
  reason: string
}

export interface MarketBrief {
  summary: string
  insights: BriefInsight[]
  recommendations: BriefRecommendations
  hiring_outlook: HiringOutlook
  run_notes: string[]
}

export interface PostingPreview {
  id: string
  title: string
  company: string
  location: string
  salary_min: number | null
  salary_max: number | null
  currency: string | null
  redirect_url: string | null
}

export interface EmployerCount {
  company: string
  count: number
}

export interface SkillMetric {
  skill: string
  posting_count: number
  share_pct: number
}

export interface AnalyticsSummary {
  demand?: {
    total_postings: number
    recency: {
      last_24h: number
      last_7d: number
      last_30d: number
      older_than_30d: number
      unknown_date: number
    }
    unique_employers: number
    top_employers: EmployerCount[]
  }
  compensation?: {
    currency: string
    disclosed_count: number
    undisclosed_count: number
    disclosure_rate: number
    disclosure_pct: number
    median: number | null
    q1: number | null
    q3: number | null
    min_annual: number | null
    max_annual: number | null
    sample_size: number
    salary_band_text: string
    assumptions: string[]
  }
  skills?: {
    top_skills: SkillMetric[]
    unique_skills_detected: number
    was_batched: boolean
    batch_count: number
  }
  confidence?: {
    overall: ConfidenceLevel
    volume: ConfidenceLevel
    compensation: ConfidenceLevel
  }
}

export interface ScoutStartRequest {
  raw_request: string
  thread_id?: string
}

export interface ScoutResumeRequest {
  thread_id: string
  answers: string
}

export interface ScoutRunResponse {
  status: 'paused' | 'completed'
  thread_id: string
  questions: string[]
  role: string | null
  location: string | null
  seniority: string | null
  work_mode: string | null
  currency: string | null
  raw_postings_count: number
  deduped_postings_count: number
  deduped_postings_preview: PostingPreview[]
  retry_count: number
  analytics_summary: AnalyticsSummary
  market_brief: MarketBrief | null
  market_brief_markdown: string | null
  run_notes: string[]
}
