"""Pydantic v2 API response, assumption, and error schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class AssumptionsPayload(BaseModel):
    """Explicit editable assumptions exposed in every response meta and PUT /api/assumptions."""

    approval_activities: list[str] = Field(default_factory=list)
    allow_missing_approval_activities: bool = True
    wait_delay_percentile: Literal["p90", "p75"] = "p90"
    min_transition_samples: int = Field(default=3, ge=1)
    baseline_median_scope: Literal["standard_only", "all_complete"] = "standard_only"
    min_variant_share: float = Field(default=0.04, gt=0.0, le=1.0)
    hourly_cost_rate: float | None = Field(default=None, ge=0.0)
    cost_rate_per_hour: float | None = Field(default=None, ge=0.0)
    cases_per_year: int | None = Field(default=None, ge=1)
    automation_speedup_pct: float = Field(default=50.0, gt=0.0, le=100.0)
    sla_target_minutes: float | None = Field(default=None, gt=0.0)
    epistemic_type: Literal["assumption"] = "assumption"


class AssumptionsPatchPayload(BaseModel):
    """PUT /api/assumptions input payload allowing partial or full updates."""

    approval_activities: list[str] | None = None
    allow_missing_approval_activities: bool | None = None
    wait_delay_percentile: Literal["p90", "p75"] | None = None
    min_transition_samples: int | None = Field(default=None, ge=1)
    baseline_median_scope: Literal["standard_only", "all_complete"] | None = None
    min_variant_share: float | None = Field(default=None, gt=0.0, le=1.0)
    hourly_cost_rate: float | None = Field(default=None, ge=0.0)
    cost_rate_per_hour: float | None = Field(default=None, ge=0.0)
    cases_per_year: int | None = Field(default=None, ge=1)
    automation_speedup_pct: float | None = Field(default=None, gt=0.0, le=100.0)
    sla_target_minutes: float | None = Field(default=None, gt=0.0)


class ResponseMeta(BaseModel):
    """Standard metadata envelope attached to every /api/* response."""

    domain: str | None
    analysis_id: str
    generated_at: str
    baseline_version: str
    n_cases: int
    assumptions_used: dict[str, Any]


class HealthStatusResponse(BaseModel):
    """Liveness response for GET /health."""

    status: str


class DomainCatalogItem(BaseModel):
    """Summary entry for a loaded or registered unseen dataset in GET /api/domains."""

    domain_id: str
    label: str = ""
    is_unseen: bool = False
    parent_domain: str | None = None
    run_id: str | None = None
    created_at: str | None = None
    n_cases: int | None = None
    source_file: str
    analysis_id: str
    baseline_version: str
    known_activities: list[str]
    profile_summary: dict[str, Any]
    quality_summary: dict[str, Any]
    baseline_summary: dict[str, Any]


class DomainsResponse(BaseModel):
    """Response schema for GET /api/domains."""

    meta: ResponseMeta
    domains: list[DomainCatalogItem]


class EpistemicMetricSchema(BaseModel):
    """Evidence-pinned metric carrying value, sample size n, formula, and epistemic type."""

    key: str
    label: str
    value: float | int | None
    unit: str | None = None
    n: int
    epistemic_type: Literal["observed fact", "computed statistic", "assumption"]
    formula: str | None = None
    note: str | None = None
    supporting_case_ids: list[str] = Field(default_factory=list)
    supporting_event_ids: list[str] = Field(default_factory=list)


class KpisResponse(BaseModel):
    """Response schema for GET /api/kpis."""

    meta: ResponseMeta
    case_counts: dict[str, Any]
    cycle_time: dict[str, Any]
    conformance_summary: dict[str, Any]
    findings_summary: dict[str, Any]
    rework_summary: dict[str, Any]
    time_split: dict[str, Any]
    sla_metrics: dict[str, Any]
    cost_metrics: dict[str, Any]
    evidence_summary: dict[str, Any] | None = None


class ProcessGraphResponse(BaseModel):
    """Response schema for GET /api/process-graph."""

    meta: ResponseMeta
    layer: Literal["observed", "standard", "diff"]
    summary: dict[str, Any]
    start_node_waits: list[dict[str, Any]]
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    epistemic_type: str


class BottlenecksResponse(BaseModel):
    """Response schema for GET /api/bottlenecks."""

    meta: ResponseMeta
    bottlenecks: list[dict[str, Any]]
    start_node_waits: list[dict[str, Any]]
    actor_workloads: list[dict[str, Any]]
    actor_step_workloads: list[dict[str, Any]]
    handoffs: list[dict[str, Any]]
    epistemic_type: str


class VariantsResponse(BaseModel):
    """Response schema for GET /api/variants."""

    meta: ResponseMeta
    min_variant_cases_threshold: int
    variants: list[dict[str, Any]]
    epistemic_type: str


class DeviationsResponse(BaseModel):
    """Response schema for GET /api/deviations."""

    meta: ResponseMeta
    by_finding_type: list[dict[str, Any]]
    by_impact: list[dict[str, Any]]
    candidate_beneficial_patterns: list[dict[str, Any]]
    harmful_patterns: list[dict[str, Any]]
    cases_needing_review: list[str]
    insufficient_evidence: bool | None = None
    evidence_note: str | None = None
    epistemic_type: str


class CasesPageResponse(BaseModel):
    """Response schema for GET /api/cases."""

    meta: ResponseMeta
    total_items: int
    total_pages: int
    page: int
    page_size: int
    sort_by: str
    sort_dir: Literal["asc", "desc"]
    items: list[dict[str, Any]]


class CaseDetailResponse(BaseModel):
    """Response schema for GET /api/cases/{case_id}."""

    meta: ResponseMeta
    case_id: str
    trace: dict[str, Any]
    conformance: dict[str, Any]
    case_attributes: dict[str, Any]
    events: list[dict[str, Any]]
    narrative: dict[str, Any]
    standard_vs_observed_diff: dict[str, Any]


class RadarDimensionSchema(BaseModel):
    """Single dimension in GET /api/health-radar."""

    key: str
    label: str
    value: float | None
    baseline_value: float | None = None
    baseline_n: int | None = None
    raw_value: float | None
    unit: str
    n: int
    formula: str
    inputs: dict[str, float | int | str | None]
    epistemic_type: Literal["observed fact", "computed statistic", "assumption"]
    note: str
    insufficient_evidence: bool | None = None


class HealthRadarResponse(BaseModel):
    """Response schema for GET /api/health-radar."""

    meta: ResponseMeta
    dimensions: list[RadarDimensionSchema]
    overall_score: float | None
    baseline_overall_score: float | None = None
    insufficient_evidence: bool | None = None
    evidence_note: str | None = None
    epistemic_type: str


class VolumeHeatmapResponse(BaseModel):
    """Response schema for GET /api/volume-heatmap."""

    meta: ResponseMeta
    mode: Literal["weekday_hour", "activity_week"]
    metric: Literal["events", "case_starts", "avg_wait"]
    timezone: str
    rows: list[str]
    cols: list[str]
    total_count: int
    max_cell_count: int
    max_avg_wait_minutes: float | None = None
    cells: list[dict[str, Any]]
    n_cases: int | None = None
    insufficient_evidence: bool | None = None
    evidence_note: str | None = None
    epistemic_type: str


class TrendsResponse(BaseModel):
    """Response schema for GET /api/trends."""

    meta: ResponseMeta
    weekly_trends: list[dict[str, Any]]
    epistemic_type: str


class AssumptionsResponse(BaseModel):
    """Response schema for GET and PUT /api/assumptions."""

    meta: ResponseMeta
    assumptions: AssumptionsPayload
    known_activities: list[str]
    policy_rules: list[dict[str, Any]]
    profile_sources: dict[str, str]


class ErrorDetailResponse(BaseModel):
    """Structured API error envelope."""

    error: str
    message: str
    details: dict[str, Any] | None = None
    quality_summary: dict[str, Any] | None = None


class UnseenCaseRowSchema(BaseModel):
    """Single evaluated case row returned by POST /api/unseen/run."""

    case_id: str
    ordered_path: list[str]
    elapsed_minutes: float
    longest_wait: dict[str, Any] | None
    status: Literal["complete", "incomplete"]
    conformance: str
    impact: str
    needs_human_approval: bool
    findings: list[dict[str, Any]]
    evidence: dict[str, Any]


class UnseenRunResponse(BaseModel):
    """Response schema for POST /api/unseen/run using frozen domain baseline."""

    meta: ResponseMeta
    run_id: str
    domain_id: str
    label: str
    parent_domain: str
    created_at: str
    n_cases: int
    baseline_version: str
    is_unseen: bool = True
    rows: list[UnseenCaseRowSchema]
    quality_summary: dict[str, Any]
    batch_summary: dict[str, Any]
    exports: dict[str, str]


class DeleteUnseenResponse(BaseModel):
    """Response schema for DELETE /api/unseen/{run_id}."""

    deleted: bool
    run_id: str
    domain_id: str
    remaining_unseen_runs: int


class SimulationPayload(BaseModel):
    """Input payload for POST /api/simulate replay simulation."""

    action: Literal["scale", "remove_step", "remove_rework_only", "cap_to_baseline_p50"] = "scale"
    target_type: Literal["transition", "activity"] = "transition"
    from_activity: str | None = None
    to_activity: str | None = None
    activity: str | None = None
    wait_speedup_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    processing_speedup_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    cost_rate_per_hour: float | None = Field(default=None, ge=0.0)
    cases_per_year: int | None = Field(default=None, ge=1)
    bootstrap_iterations: int | None = Field(default=None, ge=50, le=5000)
    random_seed: int | None = None


class SimulationResponse(BaseModel):
    """Response schema for POST /api/simulate quantified case replay."""

    meta: ResponseMeta
    spec: dict[str, Any]
    n_evaluated_complete_cases: int
    n_incomplete_excluded: int
    n_affected_cases: int
    cap_target_minutes: float | None = None
    before: dict[str, Any]
    after: dict[str, Any]
    delta: dict[str, Any]
    money_saved: dict[str, Any]
    cost_assumptions: dict[str, Any]
    compliance_warnings: list[dict[str, Any]]
    affected_cases_sample: list[dict[str, Any]]
    supporting_event_ids: list[str]
    insufficient_evidence: bool | None = None
    evidence_note: str | None = None
    epistemic_type: str
    caveat: str


class RecommendationsResponse(BaseModel):
    """Response schema for GET /api/recommendations ranked optimization actions."""

    meta: ResponseMeta
    ranking_rule: str
    cost_assumptions: dict[str, Any]
    recommendations: list[dict[str, Any]]
    insufficient_evidence: bool | None = None
    evidence_note: str | None = None
    epistemic_type: str


class SopAdoptPayload(BaseModel):
    """Input body for POST /api/sop/adopt."""

    candidate_id: str
    reason: str | None = None
    author: str | None = None


class SopRejectPayload(BaseModel):
    """Input body for POST /api/sop/reject."""

    candidate_id: str
    reason: str
    author: str | None = None


class SopRevertPayload(BaseModel):
    """Input body for POST /api/sop/revert."""

    target_version: str | None = None
    reason: str | None = None
    author: str | None = None


class SopCandidatesResponse(BaseModel):
    """Response schema for GET /api/sop/candidates."""

    meta: ResponseMeta
    scope: str
    active_sop_version: str
    support_rule: str
    min_support_threshold: int
    ranking_rule: str
    candidates: list[dict[str, Any]]
    below_threshold_candidates: list[dict[str, Any]]
    rejected_candidates: list[dict[str, Any]]
    excluded_variant_counts: dict[str, int]
    epistemic_type: str


class SopActionResponse(BaseModel):
    """Response schema for POST /api/sop/adopt, /api/sop/reject, and /api/sop/revert."""

    meta: ResponseMeta
    action: str
    active_sop_version: str
    previous_sop_version: str | None
    candidate_id: str | None = None
    overlay_json: dict[str, Any]
    changelog_md: str
    before_conformance_counts: dict[str, int]
    after_conformance_counts: dict[str, int]
    loaded_before_conformance_counts: dict[str, int]
    loaded_after_conformance_counts: dict[str, int]
    unseen_before_conformance_counts: dict[str, int] | None = None
    unseen_after_conformance_counts: dict[str, int] | None = None


class SopVersionsResponse(BaseModel):
    """Response schema for GET /api/sop/versions."""

    meta: ResponseMeta
    active_sop_version: str
    versions: list[dict[str, Any]]
    guardrails: list[dict[str, Any]]


class SopDiffResponse(BaseModel):
    """Response schema for GET /api/sop/diff."""

    meta: ResponseMeta
    from_version: str
    to_version: str
    base_workbook_routes: list[dict[str, Any]]
    added_routes: list[dict[str, Any]]
    removed_routes: list[dict[str, Any]]
    unchanged_adopted_routes: list[dict[str, Any]]
    guardrails: list[dict[str, Any]]
    from_conformance_counts: dict[str, int]
    to_conformance_counts: dict[str, int]
    conformance_count_deltas: dict[str, int]
    changelog_md: str
    epistemic_type: str


class CopilotRequest(BaseModel):
    """Input body for POST /api/copilot."""

    question: str = Field(..., min_length=1, max_length=2000)
    domain: str | None = None


class CopilotClaimSchema(BaseModel):
    """Atomic evidence-grounded claim emitted by Copilot."""

    statement: str
    epistemic_type: str
    tool: str
    case_ids: list[str]
    event_ids: list[str]


class CopilotResponse(BaseModel):
    """Response schema for POST /api/copilot grounded Q&A."""

    meta: ResponseMeta
    intent: str
    router_mode: str
    tools_used: list[str]
    answer: str
    claims: list[CopilotClaimSchema]
    epistemic_tags: list[str]
    cited_case_ids: list[str]
    cited_activities: list[str]
    cited_event_ids: list[str]
    grounding_verified: bool
    fallback_reason: str | None = None
    tool_facts_preview: dict[str, Any]


class MlStatusResponse(BaseModel):
    """Response schema for GET /api/ml/status feature flag check."""

    enabled: bool
    experimental: bool = True
    model_type: str
    note: str
    loaded_domains: list[str]


class MlAnomalousStepSchema(BaseModel):
    """Per-step reconstruction loss hotspot inside ML second opinion."""

    position: int
    activity: str
    token_nll: float
    expected_prob: float


class MlCaseScoreSchema(BaseModel):
    """Per-case secondary ML anomaly score without modifying rule conformance."""

    case_id: str
    recon_error: float
    frozen_threshold: float
    percentile_rank: float
    ml_flagged: bool
    rule_flagged: bool | None = None
    agreement_label: str | None = None
    top_anomalous_steps: list[MlAnomalousStepSchema]
    epistemic_type: str
    experimental: bool = True


class MlScoresResponse(BaseModel):
    """Response schema for GET /api/ml/scores."""

    meta: ResponseMeta
    experimental: bool = True
    scope: str
    artifact_version: str
    frozen_threshold: float
    training_summary: dict[str, Any]
    agreement_summary: dict[str, Any]
    scores: list[MlCaseScoreSchema]


class MlValidationResponse(BaseModel):
    """Response schema for GET /api/ml/validation honest overlap & failure report."""

    meta: ResponseMeta
    experimental: bool = True
    artifact_version: str
    frozen_threshold: float
    training_summary: dict[str, Any]
    validation_summary: dict[str, Any]


