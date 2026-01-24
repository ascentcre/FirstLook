/**
 * Type definitions for FirstLook application
 */

// Lead interface matching API response
export interface Lead {
  taxpayer_number: string
  taxpayer_name: string
  location_city: string | null
  location_address: string | null
  naics_code: string | null
  naics_description: string | null
  responsibility_begin_date: string | null
  days_since_permit: number | null
  existing_location_count: number
  lead_score: number
  lead_status: string
  google_url: string
  linkedin_url: string
}

// API response types
export interface LeadsResponse {
  leads: Lead[]
  total: number
  generated_at: string
}

export interface CallLogRequest {
  taxpayer_number: string
  outcome: CallOutcome
  notes?: string | null
  decision_maker_name?: string | null
  decision_maker_title?: string | null
  phone_found?: string | null
  email_found?: string | null
  space_need_sf?: number | null
  target_submarket?: string | null
  timeline?: string | null
  objection?: string | null
  would_call_again?: boolean | null
  lead_quality_actual?: number | null
}

export interface CallLogResponse {
  success: boolean
  call_id: number
}

// Call outcome options
export type CallOutcome =
  | 'no_answer'
  | 'voicemail'
  | 'wrong_number'
  | 'not_interested'
  | 'already_has_space'
  | 'too_early'
  | 'interested'
  | 'meeting_scheduled'

export interface CallOutcomeOption {
  value: CallOutcome
  label: string
}

// Lead status types
export type LeadStatus =
  | 'golden_window'
  | 'expansion'
  | 'rocket_ship'
  | 'distressed'
  | 'new_entrant'
  | 'owner_occupied'
  | 'home_based'
  | 'under_review'
  | 'standard'
  | 'stale'

export interface LeadStatusInfo {
  icon: string
  label: string
  color: string
}

// Stats response types
export interface StatBucket {
  label: string
  total: number
  converted: number
  rate: number
}

export interface StatsResponse {
  period: string
  activity: {
    total_calls: number
    conversations: number
    meetings: number
  }
  by_lead_status: Array<{
    status: string
    total: number
    converted: number
    rate: number
  }>
  by_naics: Array<{
    naics_prefix: string
    total: number
    converted: number
    rate: number
  }>
  by_timing: Array<{
    bucket: string
    total: number
    converted: number
    rate: number
  }>
}

// API Error types
export interface ApiError {
  detail: string
  status?: number
}

// Component prop types
export interface CallLogModalProps {
  lead: Lead
  onClose: () => void
  onSaved: () => void
  apiUrl: string
}
