# Innovedam 2.0 — Process Intelligence & Conformance Benchmarking Workbench

**Domain-agnostic, evidence-first process analytics, conformance checking, replay simulation, SOP evolution, and grounded Q&A across heterogeneous operational event logs.**

Designed and built against strict zero-hardcoding and reproducibility contracts ([`AGENTS.md`](./AGENTS.md)) — running identically across **`PS03_1_Client_Delivery`**, **`PS03_2_Procure_to_Pay`**, **`PS03_3_IT_Incident`**, **`PS03_4_Employee_Onboarding`**, and unseen batch uploads without domain-specific code branches or embedded literals.

---

## 1. Problem Statement

Enterprise process teams frequently possess multi-sheet operational logs whose event schemas, timezones, SLA targets, cost rates, and compliance controls differ completely across departments. Naive process-mining scripts either hardcode column/activity names for one workflow or conflate statistical correlation, user assumptions, and primary facts — rendering unseen evaluation batches unreliable and opaque.

**Innovedam 2.0** solves this by:
1. **Learning rules & schema mappings strictly from each workbook's own metadata** (`Readme`, `SOP`, `Rules`, `Policies`, or explicit UI confirmation on ambiguous headers).
2. **Separating fit from apply (`strict fit/apply split`)**: public baselines (`BaselineStats` transition `p90`/`p75` distributions, medians, frozen ML autoencoders) are fitted once on the public cohort and applied frozen to small unseen batches without recomputing percentiles or z-scores.
3. **Tagging every metric and finding cleanly** with its epistemic source (`observed fact`, `computed statistic`, `assumption`) and backing `event_ids`.
4. **Maintaining pure engine separation**: core analytics run in zero-I/O pure `pandas`, while `PM4Py` (DFG/TBR/alignment cross-check) and the `PyTorch` sequence autoencoder (feature-flagged secondary signal) never alter primary benchmark metrics.

---

## 2. System Architecture

```mermaid
flowchart TB
    WB["Workbooks (.xlsx) / Unseen Upload (.xlsx, .csv)"] --> Ingest["ingest.py & profile.py<br/>Schema Detection + UTC Normalization + QualitySummary"]
    Ingest --> Engine

    subgraph Engine["Pure-Pandas Zero-I/O Benchmark Engine (backend/engine/)"]
        Recon["reconstruct.py<br/>CaseTrace + Wait/Proc Decomposition"]
        Conf["conformance.py<br/>fit_baseline / apply_baseline (Frozen)"]
        Anal["analytics.py<br/>DFG, Bottlenecks, Variants, Trends"]
        Opt["optimize.py<br/>Bootstrap CI Replay + Recommendations"]
        SOP["sop_evolution.py<br/>Desire-Path Overlay + Guardrails"]
        Cop["copilot.py<br/>Deterministic Router + Grounded Narration"]
        Views["views.py<br/>Paginated Case Explorer + Explanations"]
        Recon --> Conf --> Anal --> Opt --> SOP --> Views
        Views --> Cop
    end

    Engine -.->|"Cross-check only (no overwrite)"| PM4Py["crosscheck.py<br/>PM4Py TBR / Alignment / DFG"]
    Engine -.->|"Secondary read-only signal (feature-flagged)"| ML["ml_autoencoder.py<br/>PyTorch CPU GRU AE (1,277 params)"]

    Engine --> API["FastAPI REST Layer (backend/app/)<br/>Upload Guard · Timeouts · Logging · No Traceback 500s"]
    ML --> API
    API -->|"HTTP/JSON + /api proxy"| UI["React + Vite + TypeScript UI (frontend/)<br/>Overview · Process Map · Cases · Variants<br/>Optimize · Unseen Test · Copilot · Settings"]
```

### Key Architectural Boundaries
- **`backend/engine/*.py`**: Pure computation over dataframes and dataclasses (`pandas`, `numpy`, `torch`). Zero file reads/writes, network calls, or global mutable state.
- **`backend/app/`**: Thin FastAPI shell (`DomainRegistry` startup snapshot cache, `X-Request-ID` + structured access logging, `413` streaming upload caps, `504` request timeout middleware, sanitized `500` JSON handler, optional env-keyed `llm_client.py`).
- **`frontend/src/`**: React 19 + Tailwind CSS v4 + `@xyflow/react` + `@dagrejs/dagre` + `@tanstack/react-virtual`, backed by OpenAPI-generated types ([`schema.d.ts`](./frontend/src/api/schema.d.ts)).

---

## 3. Canonical Data Model

| Model | Scope | Key Fields & Canonical Invariants |
|---|---|---|
| `DomainProfile` | Workbook rules & SOP | `domain_id`, `sop_digest`, `standard_paths`, `authorized_alternatives` (with condition predicates), `mandatory_controls`, `terminal_activities`, `time_convention`, `cost_rates`, `source_of_each_field`. |
| Canonical `events` | Ingested UTC table | Normalized `event_id`, `case_id`, `activity`, `timestamp` (UTC), `lifecycle`, `resource`, `step_instance`, plus `QualitySummary` (`detection_confidence`, `quarantined_rows`, `dropped_duplicate_row_refs`). |
| `CaseTrace` | Single reconstructed case | `case_id`, `ordered_path`, `event_ids`, UTC `start_ts` / `end_ts`, `elapsed_minutes` (`float`), `waits` (`TransitionWait`), `processing` (`ActivityProcessing`), `longest_wait`, `status` (`complete \| incomplete`), `reconciliation_gap_minutes`, `clock_anomalies`. |
| `BaselineStats` | Frozen public reference | `schema_version`, `sop_digest`, `fitted_at_utc`, complete & standard `elapsed_minutes` quantiles (`median`, `p75`, `p90`), per-transition wait thresholds (`>= min_transition_samples`), `median` per step. Never refitted during `apply`. |
| `CaseConformance` | Rule evaluation | `conformance` (`STANDARD \| AUTHORIZED_ALTERNATIVE \| DEVIATING \| INCOMPLETE`), `impact` (`harmful \| beneficial \| candidate_beneficial \| investigate \| neutral`), `findings` (each carrying `finding_type`, `expected`, `observed`, `reason`, `event_ids`, `epistemic_type`). |
| `ViewAssumptions` | Explicit user knobs | `approval_activities`, `wait_delay_percentile` (`p90 \| p75`), `min_transition_samples`, `min_variant_share`, `hourly_cost_rate`, `cases_per_year`, `automation_speedup_pct`, `sla_target_minutes`. All explicitly editable via UI & `PUT /api/assumptions`. |

---

## 4. Rubric Traceability Matrix

| Requirement | Implementation Evidence | Verification |
|---|---|---|
| **Domain-agnostic engine (0 hardcoding)** | [`profile.py`](./backend/profile.py), [`ingest.py`](./backend/ingest.py), [`engine/*.py`](./backend/engine) | [`test_zero_hardcoded_activity_domain_or_kpi_literals_in_source`](./backend/tests/test_production_hardening.py), [`no-hardcoded-data.test.ts`](./frontend/tests/no-hardcoded-data.test.ts) |
| **Canonical UTC time & exact decomposition** | [`reconstruct.py`](./backend/engine/reconstruct.py) (`abs(reconciliation_gap_minutes) < 1e-9`) | [`test_reconstruct.py`](./backend/tests/test_reconstruct.py) + independent `pandas` parity check in [`test_api.py`](./backend/tests/test_api.py) |
| **Strict fit / apply separation** | [`conformance.py`](./backend/engine/conformance.py) (`fit_baseline`, `apply_baseline`), [`registry.py`](./backend/app/registry.py) | [`test_unseen.py`](./backend/tests/test_unseen.py) (`1`-case & `25`-case batches preserve server `baseline_summary`) |
| **Evidence & epistemic discipline** | Every finding emits `event_ids` + `epistemic_type` (`observed fact` \| `computed statistic` \| `assumption`); `"associated with"` + `n=` wording | [`CaseDetailDrawer.tsx`](./frontend/src/components/domain/CaseDetailDrawer.tsx), [`ResourceSwimlaneTimeline.tsx`](./frontend/src/components/domain/ResourceSwimlaneTimeline.tsx) |
| **Overview + X-Ray Process Map + Cases** | [`Overview.tsx`](./frontend/src/pages/Overview.tsx), [`ProcessMap.tsx`](./frontend/src/pages/ProcessMap.tsx), [`Cases.tsx`](./frontend/src/pages/Cases.tsx) | [`pagesSmoke.test.tsx`](./frontend/tests/pagesSmoke.test.tsx) (`32` domain×page smoke tests) |
| **What-If Simulator + SOP Evolution** | [`optimize.py`](./backend/engine/optimize.py), [`sop_evolution.py`](./backend/engine/sop_evolution.py), [`Optimize.tsx`](./frontend/src/pages/Optimize.tsx) | [`test_optimize.py`](./backend/tests/test_optimize.py), [`test_sop_evolution.py`](./backend/tests/test_sop_evolution.py) |
| **Unseen Batch Test + Grader** | [`unseen_routes.py`](./backend/app/routes/unseen_routes.py), [`BatchUploadPanel.tsx`](./frontend/src/components/domain/BatchUploadPanel.tsx), [`answerKeyGrader.ts`](./frontend/src/utils/answerKeyGrader.ts) | [`test_unseen.py`](./backend/tests/test_unseen.py), [`answerKeyGrader.test.ts`](./frontend/tests/answerKeyGrader.test.ts) |
| **Grounded Copilot (no math in LLM)** | [`copilot.py`](./backend/engine/copilot.py), [`llm_client.py`](./backend/app/llm_client.py), [`DockedCopilotPanel.tsx`](./frontend/src/components/domain/DockedCopilotPanel.tsx) | [`test_copilot.py`](./backend/tests/test_copilot.py) (20 questions across 4 domains with keys removed + hallucination rejection) |
| **Feature-flagged ML second opinion** | [`ml_autoencoder.py`](./backend/engine/ml_autoencoder.py), [`ml_routes.py`](./backend/app/routes/ml_routes.py), [`docs/ML_VALIDATION.md`](./docs/ML_VALIDATION.md) | [`test_ml_second_opinion.py`](./backend/tests/test_ml_second_opinion.py) (byte-identical benchmarks when off vs on) |
| **Hardening, Determinism & Packaging** | `Makefile`, [`run.sh`](./run.sh), `Dockerfile`s, `docker-compose.yml`, [`verify_determinism.py`](./backend/scripts/verify_determinism.py) | [`test_production_hardening.py`](./backend/tests/test_production_hardening.py) (`413`/`504`/`500` guards + 2-run diff) |

---

## 5. Assumptions & Limitations

### Explicit User-Editable Assumptions (`epistemic_type: "assumption"`)
- **Hourly Cost Rate (`hourly_cost_rate` / `cost_rate_per_hour`)**: Derived from workbook `cost_rates` metadata when present; otherwise `ViewAssumptions` leaves KPI rework cost explicitly `null` (`assumption`-gated), while interactive optimization simulations fall back cleanly to an editable `OptimizationAssumptions` default (`$75/hr`) tagged `assumption` in both API JSON and the UI [`CostAssumptionChip`](./frontend/src/components/domain/CostAssumptionChip.tsx).
- **SLA Target (`sla_target_minutes`)**: Left `null` unless workbook rules provide it or the user supplies an explicit value in **Data & Assumptions**; gauge needles compare against the computed standard baseline median when `sla_target_minutes` is unset.
- **Delay Threshold (`wait_delay_percentile`)**: Configurable `p90` (default) vs `p75` over transitions with sample size `>= min_transition_samples` (`3`).
- **Automation Speedup (`automation_speedup_pct`)**: Editable percentage (`50%` default) used solely for `"automate_step"` scenarios.

### Known Limitations
1. **Synthetic Benchmarks & Small Sample Size (`N = 125` / domain)**: All four PS-03 datasets are clean `125`-case synthetic logs (`~68–75` normal complete traces, `~4–6` `INCOMPLETE` cases). Rare path support thresholding (`min_variant_share`, minimum `5` cases at `N=125`) and bootstrap CI widths explicitly surface low-`n` uncertainty (`insufficient_evidence` tag).
2. **Associational, Not Causal**: Resource workload delays, skip co-occurrences, and replay estimates describe statistical associations (`"associated with ... (n=...)"`), never proven root-cause causality without controlled process experiments.
3. **ML Autoencoder Timing Blind Spot**: As documented in [`docs/ML_VALIDATION.md`](./docs/ML_VALIDATION.md), the activity-sequence autoencoder inspects step ordering without timestamps and detects **`100%`** of `REWORK_LOOP` and `SKIPPED_MANDATORY_CONTROL` deviations, while catching only **`32.6%–43.9%`** of `QUEUE_DELAY` cases (exclusively when paired with structural anomalies). Pure sequence anomalies must **never** override deterministic wait-tail detection.
4. **Right-Censoring (`INCOMPLETE` Cases)**: Open traces lack a terminal event; they are explicitly excluded from `DEVIATING` control-skip accusations and turnaround medians (`Policy P4`), while included cleanly in raw counts.
5. **In-Memory Session State**: Adopted SOP versions (`v1 -> v(n+1)`) and the latest `/api/unseen/run` inspection pool are stored thread-safely in process memory per server worker (`uvicorn` single-worker default).

---

## 6. How Unseen Batch Evaluation Works (`POST /api/unseen/run`)

1. **Upload & Input Guard**: Upload `.xlsx` or `.csv` (`<= 25 MB` streamed chunk guard; HTTP `413` if oversized, `400` on unsupported extension, `422` on empty/corrupted payload).
2. **Schema Inference & Low-Confidence Confirmation**: `ingest.py` scores columns via value/name heuristics; if required fields drop below threshold, HTTP `422 schema_detection_low_confidence` returns scored candidate columns so the user can confirm overrides without guessing silently.
3. **Frozen Apply Mode**: Traces are reconstructed in canonical UTC (`reconstruct_log`) and evaluated strictly against the server's **frozen** public `BaselineStats` (`apply_baseline`). New batches **never** mutate baseline medians, `p90` cutoffs, or ML percentiles.
4. **Data-Quality-First Display & Exports**: UI renders `QualitySummary` counts, quarantine rows, timezone provenance, and mapping confidence before displaying per-case `ordered_path`, `elapsed_minutes`, `longest_wait`, conformance, evidence `event_ids`, processing duration (`ms`), and downloadable **CSV / JSON** exports.
5. **Client-Side Answer-Key Self-Grader**: Uploading an answer-key CSV (`case_id, ordered_path, elapsed_minutes, longest_wait_minutes`, optional conformance/findings) computes exact path match %, elapsed/longest-wait MAE & Max error, and Flagged-Set F1 in-browser ([`answerKeyGrader.ts`](./frontend/src/utils/answerKeyGrader.ts)).

---

## 7. Quick Start (One-Command Run & Containers)

> **Data Setup Prerequisite:** Per [`AGENTS.md`](./AGENTS.md), raw `.xlsx`/`.xls` workbooks are excluded from Git. Ensure the four PS-03 `.xlsx` files reside in `./data/` (or set `INNOVEDAM_DATA_DIR=/path/to/workbooks`).

### Local One-Command Launch (macOS / Linux)
```bash
cp .env.example .env          # Optional: configure overrides or API keys
./run.sh                      # Or: make run
```
`./run.sh` verifies `./data/*.xlsx`, ensures Python (`uv sync --dev`) and Node (`npm ci`) dependencies, starts FastAPI on `http://127.0.0.1:8000` and Vite on `http://127.0.0.1:5173`, waits cleanly for `/health`, and tears down both processes on `Ctrl+C`.

### Docker Compose
```bash
docker compose up --build     # Or: make docker
# Open http://127.0.0.1:5173 (Nginx proxies /api/* -> backend:8000)
```

### Verification Commands (`Makefile`)
```bash
make test         # Backend pytest + coverage report; Frontend Vitest smoke + tsc + vite build
make cold-start   # Wipes cached ML artifacts & runs 2-pass full API diff across all 4 domains
make audit        # Zero hardcoded domain/activity/cost/KPI literal checks
```

---

## 8. Observed Evaluation Evidence

All figures below were measured directly on the real PS-03 workbooks in this workspace:

### Backend Test Suite & Line Coverage (`uv run pytest --cov --cov-report=term-missing`)
- **Result:** **`49 passed` (`0` failed)** across 13 test suites; **`90%` overall coverage** (`5,987` statements across `app/`, `engine/`, `ingest.py`, `profile.py`, `crosscheck.py`, `baseline_io.py`, `ml_artifacts.py`), including **`100%`** statement coverage across all 8 domain API route modules and Pydantic schemas.

### Metamorphic Ground-Truth Mutations & 25-Case Hold-Out Parity ([`test_unseen.py`](./backend/tests/test_unseen.py))
- **10/10 metamorphic mutations × 4 domains (`40` ground-truth cases):** Deleted mandatory control, duplicated approval, rework loop insertion, 24h queue wait delay, incomplete truncation, authorized/unauthorized alternative paths, combined defects, shuffled rows, mixed Excel-serial/UTC/slash/`+05:30` timestamps, and fully renamed CSV columns — **`100%` exact path, elapsed, longest-wait, and finding parity**.
- **25-case held-out unseen batches × 4 domains (`POST /api/unseen/run`):** **25/25** exact `ordered_path` match (**`100.00%`**), **`0.00 min`** elapsed MAE, **`0.00 min`** longest-wait MAE, **`1.0000`** Flagged-Set F1 (`85.2–106.1 ms` runtime per domain).

### Cold-Start & Full-Pipeline Determinism ([`verify_determinism.py`](./backend/scripts/verify_determinism.py))
- Deleting cached artifacts and executing two full independent pipeline passes across **93** JSON API endpoint snapshots (`/api/domains`, `/api/kpis`, `/api/process-graph` × 3 layers, `/api/bottlenecks`, `/api/variants`, `/api/deviations`, `/api/cases`, `/api/cases/{id}`, `/api/health-radar`, `/api/volume-heatmap`, `/api/trends`, `/api/assumptions`, `/api/recommendations`, `/api/sop/*`, `/api/ml/*`, `/api/simulate`, `/api/copilot`, and `/api/unseen/run` across all 4 domains) produced **zero semantic or analytical diffs**.

### PM4Py Cross-Check & ML Validation
- **PM4Py Cross-Check ([`docs/CROSSCHECK.md`](./docs/CROSSCHECK.md)):** **`125/125`** binary control-flow fitness agreement and **`100%`** DFG count agreement (`12` edges each; `878 / 886 / 864 / 870` transitions) across all 4 domains.
- **ML Second Opinion ([`docs/ML_VALIDATION.md`](./docs/ML_VALIDATION.md)):** Compact 1-layer GRU (`1,277` params, `3.11–3.38 s` CPU fit/domain) achieves **`0.8713–0.9159`** OOF F1 (`1.0000` recall) on `DEVIATING` conformance, leaves all benchmark JSON responses **byte-identical** with the feature flag ON vs OFF, and exposes pure `QUEUE_DELAY` misses transparently (`32.6%–43.9%` recall).

### Frontend Smoke Tests & Literal Audit
- **`npm run test` (`vitest run`):** **`79 passed`** (`4` answer-key grader tests, `42` no-hardcoded-data UI source scans, `32` real-data page render smoke tests covering all `8` routes × all `4` domains, plus `RootErrorBoundary` no-stack-trace assertion).
- **`npm run build` (`tsc --noEmit && vite build`):** **`0` TypeScript or Vite bundler errors** (`2,322` modules transformed cleanly).

---

## 9. Contribution & Disclosure

### Code Provenance
- All domain-agnostic ingestion helpers, profiling, pure-pandas trace reconstruction, baseline fit/apply conformance logic, analytics, bootstrap simulation, SOP desire-path evolution, grounded Copilot templates, PyTorch GRU autoencoder helpers, FastAPI shell, and React frontend components were authored specifically inside this repository. Zero external proprietary code snippets or benchmark domain files were copied into application sources.

### Third-Party Libraries

#### Backend (`Python 3.12`, locked via [`backend/uv.lock`](./backend/uv.lock))
| Library | Locked Version | Role |
|---|---|---|
| `fastapi` | `0.165.0` | REST routing, dependency injection, OpenAPI schema, structured handlers |
| `uvicorn` | `0.55.0` | ASGI HTTP server |
| `pydantic` | `2.14.4` | Strict request/response schema validation |
| `pandas` | `3.1.1` | Core zero-I/O tabular/event reconstruction, analytics & conformance engine |
| `numpy` | `2.5.5` | Quantile computations & seeded bootstrap resampling |
| `scipy` | `1.18.1` | Statistical primitives supporting `pandas` / `pm4py` |
| `openpyxl` | `3.1.5` | Excel `.xlsx` multi-sheet metadata & serial timestamp ingestion |
| `pm4py` | `2.7.23.15` | Secondary Petri net replay, alignment, and DFG cross-check ([`crosscheck.py`](./backend/crosscheck.py)) |
| `torch` | `2.15.0` | CPU-only feature-flagged Denoising GRU Sequence Autoencoder |
| `python-multipart` | `0.0.34` | Streaming multipart `.xlsx`/`.csv` uploads on `/api/unseen/run` |
| `httpx` | `0.29.0` | Optional env-keyed REST transport for Copilot + FastAPI `TestClient` |
| `pytest` / `pytest-cov` / `coverage` | `9.2.0` / `7.1.0` / `7.17.5` | Automated regression, metamorphic & coverage test harness |

#### Frontend (`Node`, resolved via [`frontend/package-lock.json`](./frontend/package-lock.json))
| Library | Installed Version | Role |
|---|---|---|
| `react` / `react-dom` | `19.3.1` | Component UI rendering |
| `react-router-dom` | `7.18.7` | Client-side routing across 8 pages |
| `@tanstack/react-query` | `5.108.4` | Typed server state caching & domain-scoped refetching |
| `@tanstack/react-virtual` | `3.14.28` | Windowed virtualization in the Cases Explorer |
| `@xyflow/react` + `@dagrejs/dagre` | `13.0.3` + `3.1.4` | Interactive layered X-Ray Process Map & forward-only DAG layout |
| `lucide-react` | `1.83.0` | Monochrome vector UI iconography |
| `tailwindcss` + `@tailwindcss/vite` | `4.3.5` | Utility-first styling system |
| `typescript` + `vite` + `openapi-typescript` | `5.9.3` / `6.4.6` / `7.13.0` | Strict static type checking, bundling & OpenAPI TS client generation |
| `vitest` + `jsdom` + `@testing-library/react` + `glob` | `4.1.12` / `29.1.1` / `16.3.3` / `14.0.6` | Automated unit, literal-scan, and 4-domain × 8-page DOM smoke suite |

#### Container Runtime & Infrastructure
- Docker base images: `python:3.12-slim`, `node:22-alpine`, `nginx:1.27-alpine`, `uv==0.6.14`.

### Tools & AI Coding Assistance Used
- **AI Coding Assistant:** **Antigravity (Google DeepMind agentic coding assistant / Gemini)** used for architecture planning, test-driven code generation, verification harness authoring, and documentation drafting — all outputs verified directly against automated pytest, Vitest, Docker Compose config validation, and fresh-clone execution runs.
- **Engineering & Verification Tooling:** `uv`, Python `3.12.13`, `pytest` / `coverage`, Node / `npm` / `Vitest`, `docker compose`, Git, and `curl`.
