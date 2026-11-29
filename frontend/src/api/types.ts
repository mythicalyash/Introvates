import type { components } from './schema'

export type ApiSchemas = components['schemas']

export type ResponseMeta = ApiSchemas['ResponseMeta']
export type DomainCatalogItem = ApiSchemas['DomainCatalogItem'] & {
  label?: string
  is_unseen?: boolean
  parent_domain?: string | null
  run_id?: string | null
  created_at?: string | null
  n_cases?: number | null
}
export type DomainsResponse = {
  meta: ResponseMeta
  domains: DomainCatalogItem[]
}
export type AssumptionsPayload = ApiSchemas['AssumptionsPayload']
export type AssumptionsPatchPayload = ApiSchemas['AssumptionsPatchPayload']
export type AssumptionsResponse = ApiSchemas['AssumptionsResponse']
export type EpistemicType = 'observed fact' | 'computed statistic' | 'assumption'

export interface EpistemicMetricItem {
  key: string
  label: string
  value: number | null
  unit?: string | null
  n: number
  epistemic_type: EpistemicType
  formula?: string | null
  note?: string | null
  supporting_case_ids?: string[]
  supporting_event_ids?: string[]
}

export interface MetricTrendDelta {
  delta?: number | null
}

export interface LongestWait {
  from_activity?: string | null
  from?: string | null
  to_activity?: string | null
  to?: string | null
  minutes: number
  event_ids: string[]
}

export interface TopBottleneckSnippet {
  from_activity: string
  to_activity: string
  total_delay_minutes: number
  p90_wait_minutes: number
  event_ids: string[]
}

export interface KpisData {
  meta: ResponseMeta
  case_counts: {
    n_total_cases: number
    n_complete_cases: number
    n_incomplete_cases: number
    completion_rate: number
    epistemic_type: string
  }
  cycle_time: {
    n: number
    mean_elapsed_minutes: number | null
    median_elapsed_minutes: number | null
    p90_elapsed_minutes: number | null
    min_elapsed_minutes: number | null
    max_elapsed_minutes: number | null
    total_elapsed_minutes: number
    standard_p50_minutes: number | null
    standard_p90_minutes: number | null
    epistemic_type: string
  }
  conformance_summary: {
    n: number
    standard_count: number
    authorized_alternative_count: number
    deviating_count: number
    incomplete_count: number
    conformant_rate_complete: number | null
    deviating_rate_complete: number | null
    impact_counts: Record<string, number>
    epistemic_type: string
  }
  findings_summary: {
    total_findings: number
    cases_with_findings: number
    by_finding_type: Record<string, number>
    epistemic_type: string
  }
  rework_summary: {
    n_evaluated_cases: number
    n_rework_cases: number
    rework_rate: number
    total_extra_minutes: number
    mean_extra_minutes_per_rework_case: number | null
    per_activity_repeat_counts: Record<string, number>
    supporting_event_ids: string[]
    epistemic_type: string
  }
  time_split: {
    n: number
    total_wait_minutes: number
    total_processing_minutes: number
    mean_wait_share: number | null
    top_bottleneck: TopBottleneckSnippet | null
    epistemic_type: string
  }
  sla_metrics: {
    sla_target_minutes: number | null
    n_evaluated_cases: number
    breach_count: number | null
    breach_rate: number | null
    breaching_case_ids: string[]
    epistemic_type: string
    note: string
  }
  cost_metrics: {
    hourly_cost_rate: number | null
    cost_per_minute: number | null
    estimated_rework_cost: number | null
    estimated_delay_cost: number | null
    estimated_processing_cost: number | null
    estimated_total_complete_cost: number | null
    total_wait_minutes?: number
    effective_cost_rate_per_hour?: number | null
    effective_cost_rate_source?: string | null
    projected_wait_debt?: number | null
    formula: string
    epistemic_type: string
    note: string
  }
  evidence_summary?: {
    mode: string
    n_total_cases: number
    n_complete_cases: number
    min_sample_threshold: number
    insufficient_evidence: boolean
    evidence_note: string
  } | null
}

export interface GraphRelatedFinding {
  finding_type: string
  count: number
  case_count: number
  example_case_ids: string[]
  event_ids: string[]
}

export interface ProcessNode {
  activity: string
  frequency: number
  case_count: number
  start_frequency: number
  end_frequency: number
  mean_processing_minutes: number | null
  median_processing_minutes: number | null
  p90_processing_minutes: number | null
  total_processing_minutes: number
  mean_initial_wait_minutes: number | null
  p90_initial_wait_minutes: number | null
  is_standard_step: boolean
  is_authorized_alternative_step: boolean
  control_label: string | null
  diff_status: string
  sop_order_index?: number | null
  skipped_case_count?: number
  skipped_case_ids?: string[]
  related_findings?: GraphRelatedFinding[]
  event_ids: string[]
}

export interface ProcessEdge {
  from_activity: string
  to_activity: string
  frequency: number
  case_count: number
  mean_wait_minutes: number | null
  median_wait_minutes: number | null
  p90_wait_minutes: number | null
  total_delay_minutes: number
  baseline_p90_wait_minutes: number | null
  exceeds_baseline_p90: boolean | null
  is_standard_edge: boolean
  is_authorized_alternative_edge: boolean
  diff_status: string
  delta_vs_baseline_p50_wait: number | null
  is_rework_edge?: boolean
  wait_percentile?: number | null
  wait_severity?: 'low' | 'elevated' | 'critical' | 'unknown'
  bottleneck_rank?: number | null
  related_findings?: GraphRelatedFinding[]
  example_case_ids: string[]
  event_ids: string[]
}

export interface StartNodeWait {
  activity: string
  frequency: number
  mean_wait_minutes: number
  median_wait_minutes: number
  p90_wait_minutes: number
  total_delay_minutes: number
  example_case_ids: string[]
  event_ids: string[]
}

export interface ProcessGraphData {
  meta: ResponseMeta
  layer: 'observed' | 'standard' | 'diff'
  summary: {
    layer: string
    total_nodes: number
    total_edges: number
    rework_edges?: number
    total_control_skips?: number
    unexpected_edges: number
    missing_edges: number
    authorized_alternative_edges: number
    exceeds_baseline_p90_edges: number
  }
  start_node_waits: StartNodeWait[]
  nodes: ProcessNode[]
  edges: ProcessEdge[]
  epistemic_type: string
}

export interface BottleneckEntry {
  rank: number
  from_activity: string
  to_activity: string
  frequency: number
  mean_wait_minutes: number
  p90_wait_minutes: number
  total_delay_minutes: number
  baseline_p90_wait_minutes: number | null
  example_case_ids: string[]
  event_ids: string[]
  insufficient_evidence?: boolean
  evidence_note?: string | null
  epistemic_type: string
}

export interface ActorWorkload {
  actor_id: string
  activity: string | null
  step_count: number
  case_count: number
  total_processing_minutes: number
  mean_processing_minutes: number | null
  incoming_wait_count: number
  total_incoming_wait_minutes: number
  mean_incoming_wait_minutes: number | null
  p90_incoming_wait_minutes: number | null
  outgoing_handoff_count: number
  mean_outgoing_handoff_minutes: number | null
  event_ids: string[]
  note: string
}

export interface ResourceHandoff {
  from_actor: string
  to_actor: string
  frequency: number
  total_wait_minutes: number
  mean_wait_minutes: number
  p90_wait_minutes: number
  example_case_ids: string[]
  event_ids: string[]
  note: string
}

export interface BottlenecksData {
  meta: ResponseMeta
  bottlenecks: BottleneckEntry[]
  start_node_waits: StartNodeWait[]
  actor_workloads: ActorWorkload[]
  actor_step_workloads: ActorWorkload[]
  handoffs: ResourceHandoff[]
  epistemic_type: string
}

export interface VariantItem {
  variant_id: string
  path: string[]
  frequency: number
  share_of_cases: number
  conformance: string
  conformance_breakdown: Record<string, number>
  mean_elapsed_minutes: number | null
  median_elapsed_minutes: number | null
  observed_span_mean_minutes: number
  insufficient_evidence: boolean
  evidence_note: string
  example_case_ids: string[]
}

export interface VariantsData {
  meta: ResponseMeta
  min_variant_cases_threshold: number
  variants: VariantItem[]
  epistemic_type: string
}

export interface FindingTypeAggregate {
  finding_type: string
  finding_occurrences: number
  distinct_cases: number
  n_complete_cases: number
  mean_elapsed_minutes: number | null
  baseline_median_minutes: number
  delta_vs_baseline_median_minutes: number | null
  impact_counts?: Record<string, number>
  primary_impact?: string | null
  example_case_ids: string[]
  event_ids: string[]
  epistemic_type: string
  note: string
}

export interface ImpactAggregate {
  impact: string
  case_count: number
  n_complete_cases: number
  mean_elapsed_minutes: number | null
  median_elapsed_minutes: number | null
  example_case_ids: string[]
  epistemic_type: string
  note: string
}

export interface CandidateBeneficialPattern {
  path: string[]
  n_cases: number
  mean_elapsed_minutes: number
  median_elapsed_minutes: number
  baseline_median_minutes: number
  mean_minutes_faster_than_median: number
  needs_human_approval: boolean
  example_case_ids: string[]
  event_ids: string[]
  epistemic_type: string
  note: string
}

export interface HarmfulPattern {
  finding_signature: string[]
  n_cases: number
  n_complete_cases: number
  mean_elapsed_minutes: number | null
  example_case_ids: string[]
  event_ids: string[]
  epistemic_type: string
  note: string
}

export interface DeviationsData {
  meta: ResponseMeta
  by_finding_type: FindingTypeAggregate[]
  by_impact: ImpactAggregate[]
  candidate_beneficial_patterns: CandidateBeneficialPattern[]
  harmful_patterns: HarmfulPattern[]
  cases_needing_review: string[]
  epistemic_type: string
}

export interface CaseSummaryItem {
  case_id: string
  status: string
  conformance: string
  impact: string
  needs_human_approval: boolean
  start_ts: string
  end_ts: string
  elapsed_minutes: number
  baseline_median_minutes: number
  step_count: number
  ordered_path: string[]
  longest_wait: LongestWait | null
  longest_wait_minutes: number
  finding_count: number
  finding_types: string[]
  rework_repeat_total: number
  route_matched: string | null
  route_authorization: string | null
  case_attributes: Record<string, unknown>
  event_ids: string[]
}

export interface CasesPageData {
  meta: ResponseMeta
  total_items: number
  total_pages: number
  page: number
  page_size: number
  sort_by: string
  sort_dir: 'asc' | 'desc'
  items: CaseSummaryItem[]
}

export interface CaseFinding {
  finding_type: string
  severity: string
  expected: string
  observed: string
  reason: string
  event_ids: string[]
  rule_ref?: string | null
}

export interface CaseEventRow {
  event_id: string
  case_id: string
  activity: string
  timestamp: string
  resource: string | null
  lifecycle: string | null
  attributes: Record<string, unknown>
}

export interface CaseDiffStep {
  index: number
  expected_activity: string | null
  observed_activity: string | null
  op: 'match' | 'extra' | 'missing' | 'reordered' | 'repeated'
  control_label: string | null
  event_ids: string[]
}

export interface CaseDetailData {
  meta: ResponseMeta
  case_id: string
  trace: {
    case_id: string
    status: string
    start_ts: string
    end_ts: string
    elapsed_minutes: number
    ordered_path: string[]
    waits: Array<{
      from_activity: string | null
      to_activity: string
      minutes: number
      event_ids: string[]
    }>
    processing: Array<{
      activity: string
      minutes: number
      event_ids: string[]
    }>
    longest_wait: LongestWait | null
    reconciliation_gap_minutes: number
    repeat_counts: Record<string, number>
    clock_anomalies: Array<Record<string, unknown>>
    event_ids: string[]
  }
  conformance: {
    case_id: string
    conformance: string
    impact: string
    needs_human_approval: boolean
    baseline_median_minutes: number
    route_matched: string | null
    route_authorization: string | null
    findings: CaseFinding[]
  }
  case_attributes: Record<string, unknown>
  events: CaseEventRow[]
  narrative: {
    headline: string
    paragraphs: string[]
    facts: EpistemicMetricItem[]
  }
  standard_vs_observed_diff: {
    target_route: string | null
    expected_path: string[]
    observed_path: string[]
    steps: CaseDiffStep[]
    summary_counts: Record<string, number>
    epistemic_type: string
  }
}

export type HealthRadarData = ApiSchemas['HealthRadarResponse']

export interface HeatmapCell {
  row: string
  col: string
  row_index: number
  col_index: number
  count: number
  case_start_count?: number
  avg_wait_minutes?: number | null
  wait_interval_count?: number
  share: number
  sample_event_ids: string[]
}

export interface VolumeHeatmapData {
  meta: ResponseMeta
  mode: 'weekday_hour' | 'activity_week'
  metric: 'events' | 'case_starts' | 'avg_wait'
  timezone: string
  rows: string[]
  cols: string[]
  total_count: number
  max_cell_count: number
  max_avg_wait_minutes?: number | null
  cells: HeatmapCell[]
  epistemic_type: string
}

export interface WeeklyTrendPoint {
  week_start_utc: string
  iso_week: string
  opened_cases: number
  completed_throughput: number
  mean_elapsed_minutes: number | null
  median_elapsed_minutes: number | null
  transition_count: number
  mean_wait_minutes: number | null
  p90_wait_minutes: number | null
  conformance_counts: Record<string, number>
  rework_cases?: number
  rework_rate?: number | null
}

export interface TrendsData {
  meta: ResponseMeta
  weekly_trends: WeeklyTrendPoint[]
  epistemic_type: string
}

export type SimulationPayload = ApiSchemas['SimulationPayload']

export interface SimulationStatsBlock {
  n: number
  mean_minutes: number
  median_minutes: number
  p90_minutes: number
  mean_ci_95?: number[]
  median_ci_95?: number[]
  p90_ci_95?: number[]
}

export interface SimulationData {
  meta: ResponseMeta
  spec: Record<string, unknown>
  n_evaluated_complete_cases: number
  n_incomplete_excluded: number
  n_affected_cases: number
  cap_target_minutes: number | null
  before: SimulationStatsBlock
  after: SimulationStatsBlock
  delta: {
    mean_saved_minutes: number
    mean_saved_ci_95: number[]
    median_saved_minutes: number
    median_saved_ci_95?: number[]
    p90_saved_minutes: number
    p90_saved_ci_95?: number[]
    bootstrap_iterations?: number
    bootstrap_seed?: number
  }
  money_saved: {
    hours_saved_per_case: number
    cost_saved_per_case: number
    annual_hours_saved: number
    annual_cost_savings: number
    annual_cost_savings_ci_95: number[]
    epistemic_type: string
    note: string
  }
  cost_assumptions: {
    cost_rate_per_hour: number
    cost_rate_source: string
    cases_per_year: number
    cases_per_year_source: string
    observed_span_days: number
    note: string
  }
  compliance_warnings: Array<{
    code: string
    severity: string
    activity: string
    control: string
    cell_refs: string[]
    n_affected_cases: number
    message: string
  }>
  affected_cases_sample: Array<{
    case_id: string
    before_minutes: number
    after_minutes: number
    saved_minutes: number
    event_ids: string[]
  }>
  supporting_event_ids: string[]
  epistemic_type: string
  caveat: string
}

export interface RecommendationItem {
  rank: number
  action_id: string
  category: string
  title: string
  target: {
    type: string
    from_activity?: string
    to_activity?: string
    activity?: string
  }
  simulation_spec: SimulationPayload | null
  projected_benefit: {
    mean_saved_minutes_per_case: number
    mean_saved_ci_95: number[]
    median_saved_minutes: number
    p90_saved_minutes: number
    annual_hours_saved: number
    annual_cost_savings: number
    annual_cost_savings_ci_95: number[]
    compliance_recovery_cases: number
    compliance_rate_gain_pct?: number
  }
  evidence: {
    sample_size_n: number
    evaluated_complete_n: number
    example_case_ids: string[]
    event_ids: string[]
    [key: string]: unknown
  }
  confidence: 'high' | 'medium' | 'low' | string
  insufficient_evidence?: boolean
  evidence_note?: string | null
  epistemic_type: string
  summary: string
  caveat: string
}

export interface RecommendationsData {
  meta: ResponseMeta
  ranking_rule: string
  cost_assumptions: SimulationData['cost_assumptions']
  recommendations: RecommendationItem[]
  insufficient_evidence?: boolean
  evidence_note?: string | null
  epistemic_type: string
}

export interface SopCandidateItem {
  rank?: number
  candidate_id: string
  path: string[]
  frequency: number
  share_of_complete_cases: number
  insufficient_evidence: boolean
  rejected: boolean
  guardrail: {
    candidate_id: string
    reason: string
    rejected_at_utc?: string
    author?: string | null
  } | null
  baseline_median_minutes: number
  variant_median_minutes: number
  variant_mean_minutes: number
  variant_p90_minutes: number
  median_minutes_saved_per_case: number
  mean_minutes_saved_per_case: number
  cases_x_minutes_saved: number
  median_saved_ci_95: number[]
  projected_benefit: {
    annual_equivalent_cases: number
    annual_hours_saved: number
    annual_cost_savings: number
    cost_assumptions: SimulationData['cost_assumptions']
  }
  evidence: {
    sample_size_n: number
    min_support_threshold: number
    mandatory_controls_satisfied: string[]
    example_case_ids: string[]
    all_case_ids: string[]
    event_ids: string[]
  }
  confidence: string
  epistemic_type: string
  summary: string
  caveat: string
}

export interface SopCandidatesData {
  meta: ResponseMeta
  scope: string
  active_sop_version: string
  support_rule: string
  min_support_threshold: number
  ranking_rule: string
  candidates: SopCandidateItem[]
  below_threshold_candidates: SopCandidateItem[]
  rejected_candidates: SopCandidateItem[]
  excluded_variant_counts: Record<string, number>
  epistemic_type: string
}

export type SopActionResponse = ApiSchemas['SopActionResponse']

export interface SopVersionEntry {
  version: string
  parent_version: string | null
  action: string
  created_at_utc: string
  author: string | null
  reason: string | null
  changelog_md: string
  adopted_routes: Array<Record<string, unknown>>
  guardrails: Array<Record<string, unknown>>
  loaded_conformance_counts?: Record<string, number>
  unseen_conformance_counts?: Record<string, number> | null
  combined_conformance_counts?: Record<string, number>
}

export interface SopVersionsData {
  meta: ResponseMeta
  active_sop_version: string
  versions: SopVersionEntry[]
  guardrails: Array<{
    candidate_id: string
    reason: string
    author?: string | null
    rejected_at_utc?: string
  }>
}

export type SopDiffResponse = ApiSchemas['SopDiffResponse']

export interface QualitySummary {
  source_file: string
  file_format: string
  domain_id: string | null
  timezone_used: string
  timezone_source: string
  sheet_selected: string
  cases_sheet_selected: string | null
  resource_sheet_selected: string | null
  column_mapping: Record<string, string | null>
  detection_confidence: Record<string, number>
  detection_reasons: Record<string, string[]>
  tie_break_rule: string
  counts: Record<string, number>
  dropped_duplicate_row_refs: string[]
  quarantined_rows: Array<{
    row_ref: string
    reasons: string[]
    raw_values: Record<string, unknown>
  }>
  warnings: string[]
}

export interface ColumnCandidate {
  column: string
  confidence: number
  reasons: string[]
  sample_values: string[]
}

export interface SchemaDetectionPayload {
  error: string
  message: string
  ambiguous_fields?: string[]
  field_confidences?: Record<string, number>
  candidates_by_field?: Record<string, ColumnCandidate[]>
  sheet_candidates?: Array<Record<string, unknown>>
  quality_summary?: QualitySummary | null
  details?: Record<string, unknown> | null
}

export interface UnseenRunData {
  meta: ResponseMeta
  run_id?: string
  domain_id?: string
  label?: string
  parent_domain?: string
  created_at?: string
  n_cases?: number
  baseline_version?: string
  is_unseen?: boolean
  rows: Array<{
    case_id: string
    ordered_path: string[]
    elapsed_minutes: number
    longest_wait: LongestWait | null
    status: 'complete' | 'incomplete'
    conformance: string
    impact: string
    needs_human_approval: boolean
    findings: CaseFinding[]
    evidence: {
      event_ids: string[]
      reconciliation_gap_minutes: number
      clock_anomalies: Array<Record<string, unknown>>
    }
  }>
  quality_summary: QualitySummary
  batch_summary: {
    mode: string
    n_cases: number
    n_complete_cases: number
    n_incomplete_cases: number
    conformance_counts: Record<string, number>
    finding_counts: Record<string, number>
    unknown_activities: string[]
    batch_complete_median_minutes: number | null
    baseline_reference_median_minutes: number
    median_delta_vs_baseline_minutes: number | null
    processing_ms: number
    epistemic_type: string
  }
  exports: {
    csv: string
    json: string
  }
}

export interface CopilotRequest {
  question: string
  domain?: string
}

export interface CopilotClaim {
  statement: string
  epistemic_type: string
  tool: string
  case_ids: string[]
  event_ids: string[]
}

export interface CopilotResponse {
  meta: ResponseMeta
  intent: string
  router_mode: string
  tools_used: string[]
  answer: string
  claims: CopilotClaim[]
  epistemic_tags: string[]
  cited_case_ids: string[]
  cited_activities: string[]
  cited_event_ids: string[]
  grounding_verified: boolean
  fallback_reason?: string | null
  tool_facts_preview: Record<string, unknown>
}

export interface MlStatusData {
  enabled: boolean
  experimental: boolean
  model_type: string
  note: string
  loaded_domains: string[]
}

export interface MlAnomalousStep {
  position: number
  activity: string
  token_nll: number
  expected_prob: number
}

export interface MlCaseScoreItem {
  case_id: string
  recon_error: number
  frozen_threshold: number
  percentile_rank: number
  ml_flagged: boolean
  rule_flagged: boolean | null
  agreement_label: 'both_flagged' | 'ml_only' | 'rules_only' | 'both_clean' | string | null
  top_anomalous_steps: MlAnomalousStep[]
  epistemic_type: string
  experimental: boolean
}

export interface MlAgreementBreakdown {
  counts: {
    both_flagged: number
    ml_only: number
    rules_only: number
    both_clean: number
    total: number
  }
  metrics: {
    precision: number
    recall: number
    f1: number
    jaccard_overlap: number
  }
  ml_only_case_ids: string[]
  rules_only_case_ids: string[]
  both_flagged_case_ids: string[]
  per_finding_detection: Record<
    string,
    {
      cases: number
      ml_flagged: number
      recall: number
    }
  >
}

export interface MlScoresData {
  meta: ResponseMeta
  experimental: boolean
  scope: string
  artifact_version: string
  frozen_threshold: number
  training_summary: Record<string, unknown>
  agreement_summary: {
    vs_all_findings?: MlAgreementBreakdown
    vs_conformance_deviating?: MlAgreementBreakdown
    epistemic_type?: string
  }
  scores: MlCaseScoreItem[]
}

export interface MlValidationData {
  meta: ResponseMeta
  experimental: boolean
  artifact_version: string
  frozen_threshold: number
  training_summary: Record<string, unknown>
  validation_summary: Record<string, unknown>
}
