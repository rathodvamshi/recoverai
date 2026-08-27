const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8004/api'

export type CaseSummary = {
  case_id: string
  status: string
  cause: string
  failure_severity: string | null
  amount_at_risk: number
  recovery_probability: number | null
  recovered_amount: number
  net_recovery: number
  attempts: number
  contacts: number
  strategy_name: string
  provider: string | null
  provider_payment_id: string | null
  provider_order_id: string | null
  provider_case_reference: string | null
  provider_payment_link_id: string | null
  updated_at: string | null
  decision: string | null
}

export type Candidate = {
  action: string
  probability: number
  cost: number
  discount_cost: number
  friction_cost: number
  expected_net_recovery: number
  rationale: string
}

export type PolicyDecision = { action: string; decision: string; reason: string }
export type Recommendations = {
  case_id: string
  candidates: Candidate[]
  policy_decisions: PolicyDecision[]
  chosen_action: string
}
export type RecommendationItem = Recommendations & {
  amount_at_risk: number
  cause: string
  failure_severity: string | null
  recovery_probability: number | null
}
export type CaseDetail = CaseSummary & {
  customer: Record<string, string | number | boolean | null>
  payment: Record<string, string | number | boolean | null>
  audit_trail: AuditEvent[]
}
export type AuditEvent = {
  event_id: string
  actor_type: string
  action: string
  evidence: Record<string, unknown>
  policy_result: string | null
  outcome: string | null
  timestamp: string
}

export type ProviderEvent = {
  provider_event_id: string
  event_type: string | null
  event_id: string | null
  provider: string | null
  amount: number | null
  currency: string | null
  status: string | null
  signature_verified: boolean
  processing_status: string
  received_at: string
  processed_at: string | null
}

export type ProviderEventsResponse = {
  case_id: string
  items: ProviderEvent[]
}
export type QueueStats = {
  total_cases: number
  by_status: Record<string, number>
  amount_at_risk_total: number
  recovered_total: number
  net_recovery_total: number
  avg_recovery_probability: number | null
  top_reasons: { reason: string; count: number }[]
  data_mode: string
  source_label: string
}
export type Outcomes = {
  by_action: { action: string; total_cases: number; recovered_cases: number; recovery_rate: number; total_recovered: number; total_net_recovery: number; avg_recovered_per_case: number }[]
  by_cause: { cause: string; total_cases: number; recovered_cases: number; recovery_rate: number; total_recovered: number; total_net_recovery: number; top_action: string | null }[]
  overall_recovery_rate: number
  overall_net_recovery: number
  data_mode: string
  source_label: string
}
export type DataModeInfo = {
  live_case_count: number
  evaluation_case_count: number
  live_provider: string | null
  evaluation_dataset_version: string | null
}

export type EvaluationMetrics = {
  total_cases_evaluated: number
  cases_with_affinity_above_threshold: number
  recovery_opportunities_identified: number
  correct_recovery_decisions: number | null
  precision: number | null
  recall: number | null
  false_positive_rate: number | null
  false_negative_rate: number | null
  recovery_rate: number
  expected_recovery: number
  potential_recovery: number
  by_intervention_type: Record<string, { count: number; recovery_rate: number; amount: number; recovered: number }>
  by_failure_reason: Record<string, { count: number; recovery_rate: number; amount: number; recovered: number }>
  by_severity: Record<string, { count: number; recovery_rate: number; amount: number; recovered: number }>
  data_mode: string
  source_label: string
  dataset_version: string
  note: string
}

export type Policy = {
  active: boolean
  auto_recovery_max_amount: number
  max_retry_attempts: number
  max_customer_contacts: number
  approval_threshold: number
  high_risk_severities: string[]
  min_cooldown_hours: number
  updated_at?: string | null
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) }, ...init })
  if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail ?? `Request failed (${response.status})`)
  return response.json() as Promise<T>
}

export const api = {
  mode: () => request<DataModeInfo>('/queue/data-mode'),
  evaluationMetrics: () => request<EvaluationMetrics>('/evaluation/metrics'),
  stats: () => request<QueueStats>('/queue/stats'),
  outcomes: () => request<Outcomes>('/queue/outcomes'),
  cases: (dataMode: 'LIVE' | 'EVALUATION' = 'LIVE') =>
    request<{ items: CaseSummary[]; total: number; data_mode: string; source_label: string }>(
      `/cases?limit=200&data_mode=${dataMode}`,
    ),
  recommendations: (caseIds: string[]) => request<{ items: RecommendationItem[] }>('/cases/recommendations', { method: 'POST', body: JSON.stringify({ case_ids: caseIds }) }),
  detail: (id: string) => request<CaseDetail>(`/cases/${id}`),
  candidates: (id: string) => request<Recommendations>(`/cases/${id}/candidates`),
  execute: (id: string) => request<{ status: string; recovered_amount: number; net_recovery: number; policy_violation: boolean; audit_trail: AuditEvent[] }>(`/cases/${id}/execute`, { method: 'POST' }),
  providerEvents: (id: string) => request<ProviderEventsResponse>(`/cases/${id}/provider-events`),
  policy: () => request<Policy>('/policy'),
  updatePolicy: (policy: Policy) => request<Policy>('/policy', { method: 'PUT', body: JSON.stringify(policy) }),
  livePayments: () => request<{ items: { payment_id: string; provider_payment_id: string | null; provider_order_id: string | null; amount: number; status: string; environment: string; provider: string | null; amount_at_risk: number; case_id: string | null }[]; total: number; data_mode: string; source_label: string }>('/queue/payments'),
  liveProviderEvents: () => request<{ items: { provider_event_id: string; event_type: string | null; event_id: string | null; provider: string | null; amount: number | null; status: string | null; signature_verified: boolean; processing_status: string; received_at: string; payload_summary: Record<string, string> | null }[]; total: number; data_mode: string; source_label: string }>('/queue/provider-events'),
}
