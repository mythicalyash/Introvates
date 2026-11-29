<!--
BEFORE SUBMITTING: search this file for "[" and replace every [bracketed] item
with a real value from your running app / repo. Delete any section or bullet for
a feature you did not actually ship (e.g. Copilot, ML second opinion).
Then delete this comment.
-->

# [Product Name]: See How Work Actually Happens

**INNOVEDAM 2026 · The Intelligent Enterprise · PS-03 "The Unwritten Process"**
Team: [Team Name] · Primary domain: [Client Delivery / Procure-to-Pay / IT Incident / Employee Onboarding]

[Product Name] reconstructs how work really flows from raw event logs, compares it against the documented SOP and its authorized alternatives, finds hidden rework, queues and skipped controls, separates risky deviations from genuine improvements, and quantifies what fixing them is worth. Every finding links to the exact events that prove it.

---

## Table of contents

1. [The problem](#1-the-problem)
2. [What it does](#2-what-it-does)
3. [Design principles](#3-design-principles)
4. [Architecture](#4-architecture)
5. [Data model](#5-data-model)
6. [How each PS-03 requirement is met](#6-how-each-ps-03-requirement-is-met)
7. [Setup and run](#7-setup-and-run)
8. [Running the unseen-data test](#8-running-the-unseen-data-test)
9. [API reference](#9-api-reference)
10. [Evaluation evidence](#10-evaluation-evidence)
11. [Assumptions](#11-assumptions)
12. [Limitations](#12-limitations)
13. [Contribution and disclosure](#13-contribution-and-disclosure)
14. [Repository layout](#14-repository-layout)

---

## 1. The problem

Documented procedures and real execution diverge. Manual approvals, repeated steps, bottlenecks, undocumented alternatives and missing controls persist without showing up in conventional reporting. Some departures are useful improvements; others are compliance risks.

In the client-delivery scenario, the SOP says `[Intake → Build → QA → Release]`. The event log shows repeat approvals, rework, skipped quality checks, an approved faster route, and cases still in progress. Management needs to know which deviations deserve investigation and which practices could improve throughput.

Industry context: process mining is established practice at large enterprises, and a 2025 peer-reviewed study (Saito & Iimura, NTT, *Journal of Information Processing*) found a large share of observed process patterns in one real system were undocumented. This project builds the same capability as an open, local, evidence-first tool.

## 2. What it does

- **Reconstructs workflows** from shuffled event logs: exact ordered path, elapsed minutes, waiting and processing time, longest wait per case.
- **Checks conformance** against the standard SOP *and* authorized alternatives. A case can carry multiple findings (e.g. rework + skipped control).
- **Finds bottlenecks** ranked by total delay (frequency × wait), with median and p90 as supporting statistics.
- **Explains every finding** with the supporting event IDs, the expected vs observed step, and a one-line deterministic reason.
- **Classifies deviations**: harmful (skipped control / unauthorized path) vs beneficial (authorized alternative that is faster) vs *candidate* (unauthorized but compliant and faster, needs a human decision).
- **Quantifies improvements** by replaying real cases with a changed step, reporting before/after statistics with a confidence interval.
- **Evolves the SOP with a human in the loop**: adopt, reject or revert a discovered shortcut; every version is stored and diffable.
- **Handles unseen data**: upload new cases and get per-case results using a frozen baseline.
- [Optional, delete if not shipped] **Copilot** that explains results in plain language but never computes numbers.
- [Optional, delete if not shipped] **ML second opinion** (sequence autoencoder), experimental and feature-flagged.

## 3. Design principles

1. **No hardcoded data.** No activity names, column names, thresholds, SLA targets, cost rates or KPI numbers in code or UI. Values come from the workbook's own rules, from statistics computed on the data, or from an explicit, editable *assumption* shown in the UI.
2. **Domain-agnostic.** The same code runs on all four PS-03 workbooks and on unseen cases with no code changes.
3. **Fit / apply split.** Baseline statistics are fitted on the public dataset, saved, and applied *frozen* to new cases. Percentiles are never recomputed on a small unseen batch.
4. **Evidence first.** Every finding carries the event IDs that support it and is labelled as observed fact, computed statistic, or assumption.
5. **Deterministic.** Same input gives identical output. Fixed tie-breaks, seeded randomness.
6. **Layered.** The benchmark engine is plain pandas with pure functions. PM4Py is used for discovery and cross-checking only. ML never alters benchmark outputs.
7. **No causal claims.** Results are phrased as "associated with" and show sample size.

## 4. Architecture

```mermaid
flowchart LR
    subgraph Input
        A[Public workbooks<br/>4 domains]
        U[Unseen upload<br/>xlsx / csv]
    end
    A --> B[Canonical loader<br/>schema detection, data-quality report]
    U --> B
    A --> C[Domain profile<br/>rules from workbook README<br/>plus SOP versions]
    B --> D[Case reconstruction engine<br/>path, elapsed, waits]
    C --> D
    D --> E[Conformance and findings<br/>multi-label, with evidence]
    C --> E
    D --> F[Analytics<br/>DFG, bottlenecks, variants]
    A -. fit once .-> G[(Frozen baseline)]
    G -- apply --> E
    G -- apply --> F
    E --> H[Optimize<br/>replay what-if, recommendations]
    F --> H
    E --> I[SOP evolution<br/>adopt / reject / revert]
    I -- new version --> C
    E --> R[Dataset registry<br/>public domains plus unseen runs]
    F --> R
    H --> J[FastAPI]
    I --> J
    R --> J
    J --> K[React front end]
    L[PM4Py cross-check] -.-> F
    L -.-> E
```

**Key flows**

- **Fit once, apply everywhere.** The public data fits the baseline a single time. Unseen uploads only *apply* the frozen baseline and never refit it.
- **SOP feedback loop.** Adopting a discovered shortcut creates a new SOP version that feeds back into the domain profile, so conformance is re-evaluated under the new rules. Reverting restores the previous version.
- **Dataset registry.** Public domains and every unseen run are registered datasets, so all pages (Overview, Process Map, Cases, Variants and Deviations, Optimize) work on unseen cases too.

**Backend:** Python 3.12, FastAPI, pandas, PM4Py (cross-check), pytest
**Frontend:** React, TypeScript, Vite, Tailwind, TanStack Query, React Flow, Recharts
**Optional:** [PyTorch (autoencoder)], [LLM provider for Copilot narration]

Routes are thin; all logic lives in `backend/engine/`.

## 5. Data model

**Canonical event table** (produced by the loader from any supported input):

| Column | Meaning |
|---|---|
| `event_id` | Stable ID (source row id, else a hash) used as evidence references |
| `case_id` | Case the event belongs to |
| `activity` | Activity name as recorded |
| `timestamp` | UTC timestamp |
| `resource` | Actor performing the activity |
| `lifecycle` | Lifecycle marker, if the source has one |
| `attributes` | All other source columns, preserved |

**Domain profile** (parsed from each workbook's README/rules): standard paths, authorized alternatives, mandatory controls, approval activities, terminal activities, wait/processing definitions, targets and cost rates if present. Each field records its source (`workbook:<sheet>!<ref>`, `inferred`, `assumption` or `missing`).

**CaseTrace** (engine output per case): ordered path, event IDs, start/end, `elapsed_minutes`, per-transition waits, per-activity processing time, `longest_wait`, repeat counts, status (`complete` / `incomplete`).

**Finding**: type, event IDs, expected vs observed step, reason. Types: `SKIPPED_MANDATORY_CONTROL`, `REPEATED_APPROVAL`, `REWORK_LOOP`, `OUT_OF_ORDER`, `EXTRA_ACTIVITY`, `QUEUE_DELAY`, `UNAUTHORIZED_FAST_PATH`, `UNKNOWN_ACTIVITY`.

**Definitions** (taken from the dataset README):
- Waiting time: [paste the README definition]
- Processing time: [paste the README definition]
- Tie-break for identical timestamps within a case: [e.g. lifecycle rank, else original row order]
- Queue-delay rule: [e.g. wait above the baseline p90 for that transition]

## 6. How each PS-03 requirement is met

| Capability the brief expects | How it is met | Where |
|---|---|---|
| Process discovery from shuffled lifecycle logs | Deterministic sort with fixed tie-break; case traces; DFG cross-checked against PM4Py | `backend/engine/reconstruct.py`, `analytics.py` |
| Conformance vs standard and authorized alternative SOPs | Rules loaded from workbook into the domain profile; multi-label findings | `profile.py`, `engine/conformance.py` |
| Bottleneck analysis, waiting/processing time, repeat work, missing controls | Per-edge wait stats, total-delay ranking, rework stats, skipped-control findings | `engine/analytics.py` |
| Explain findings with event evidence, avoid unsupported causal claims | Evidence event IDs on every finding; deterministic reasons; "associated with" language | all engine modules, case drawer UI |
| Recommend changes, quantify benefits, handle new cases | Replay simulation with bootstrap CI; ranked recommendations; frozen-baseline unseen run | `engine/optimize.py`, `/api/unseen/run` |

## 7. Setup and run

**Requirements:** Python 3.12, Node [version], [Docker (optional)]

```bash
# 1. Data: place the released workbooks in ./data
#    PS03_1_Client_Delivery.xlsx, PS03_2_Procure_to_Pay.xlsx,
#    PS03_3_IT_Incident.xlsx, PS03_4_Employee_Onboarding.xlsx

# 2. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port [8000]

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev
```

One-command alternative: `[make dev]` or `[docker compose up]`.

Open `http://localhost:[5173]`. The dataset selector in the header switches between the four domains. No internet connection or paid API is required.

Environment variables: see `.env.example`. [Optional: `LLM_API_KEY` enables LLM narration in the Copilot; without it the Copilot uses deterministic templates.]

## 8. Running the unseen-data test

**From the UI:** go to **Unseen Test**, choose the domain, drop in an `.xlsx` or `.csv` containing the new cases, and click **Run analysis**. You get a data-quality report, a per-case results table (ordered path, elapsed minutes, longest wait, status, conformance, findings with evidence), and CSV/JSON export. The run is also registered as a dataset, so Overview, Process Map, Cases and Variants & Deviations show the unseen cases too.

**From the command line:**

```bash
curl -X POST http://localhost:[8000]/api/unseen/run \
  -F "file=@unseen_cases.xlsx" \
  -F "domain=[domain_id]"
```

**Notes on behavior:**
- The frozen baseline from the public data is applied; nothing is refit on the uploaded batch.
- A file with only an `Event_Log` sheet is accepted; columns are detected by content, with a confirmation step if confidence is low.
- Unknown activities are flagged `UNKNOWN_ACTIVITY`; open cases are reported as `incomplete`, not treated as finished.

## 9. API reference

All analytics endpoints accept `?domain=<domain_id>`. Every response includes `meta` (`domain`, `analysis_id`, `generated_at`, `baseline_version`, `n_cases`, `assumptions_used`).

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/domains` | Public datasets and registered unseen runs |
| GET | `/api/kpis` | Conformance, rework, cycle time, cost of waiting |
| GET | `/api/process-graph` | Nodes/edges; layers: observed, standard, diff |
| GET | `/api/bottlenecks` | Ranked by total delay, with p90 |
| GET | `/api/variants` | Variants with frequency, elapsed, conformance |
| GET | `/api/deviations` | Findings taxonomy with counts |
| GET | `/api/cases` | Filterable, sortable, paginated case list |
| GET | `/api/cases/{id}` | Trace, waits, findings with evidence, narrative |
| GET | `/api/trends`, `/api/volume-heatmap` | Time-based views |
| GET/PUT | `/api/assumptions` | View and edit assumptions (e.g. cost rate) |
| POST | `/api/simulate` | Replay-based what-if |
| GET | `/api/recommendations` | Ranked, evidence-backed actions |
| GET/POST | `/api/sop/...` | Candidates, adopt, reject, revert, versions, diff |
| POST | `/api/unseen/run` | Analyze unseen cases with the frozen baseline |
| DELETE | `/api/unseen/{run_id}` | Remove a stored unseen run |
| POST | `/api/copilot` | [Optional] Explanations with cited evidence |

Interactive docs: `http://localhost:[8000]/docs`.

## 10. Evaluation evidence

> Replace every placeholder with real output from your test runs. Do not report numbers you did not measure.

**Metamorphic tests.** Real cases from each workbook were mutated with known ground truth and the engine was checked for exact recovery of path, elapsed minutes, longest wait and findings.

| Scenario | Domains tested | Result |
|---|---|---|
| Mandatory control deleted | [4/4] | [pass/fail] |
| Approval duplicated | [4/4] | [pass/fail] |
| Rework loop inserted | [4/4] | [pass/fail] |
| Added delay before a step | [4/4] | [pass/fail] |
| Case truncated (incomplete) | [4/4] | [pass/fail] |
| Authorized alternative path | [4/4] | [pass/fail] |
| Combined mutations | [4/4] | [pass/fail] |
| Shuffled rows / changed timestamp formats / renamed columns | [4/4] | [pass/fail] |

**Hold-out self-grade.** [N] public cases per domain were held out and run through `/api/unseen/run`: path match [x]%, elapsed-minutes error [x], longest-wait error [x], findings F1 [x].

**Determinism.** Two full runs produced identical outputs: [yes / diff summary].

**Performance.** [25] cases analyzed in [X] ms.

**Cross-check.** DFG edge counts match PM4Py's `discover_dfg`: [yes/no]. Rule-based conformance vs PM4Py disagreements are logged in `docs/CROSSCHECK.md`: [summary].

**Failure scenarios handled:** malformed file, missing timestamps (quarantined with row references), unknown activity, missing Cases sheet, low column-detection confidence, missing baseline file.

[Optional] **ML second opinion.** Overlap with rule-based findings and failure cases are in `docs/ML_VALIDATION.md`. With the feature flag off, benchmark outputs are byte-identical.

## 11. Assumptions

- Waiting/processing definitions follow the dataset README ([cite section]).
- Cost of waiting uses `cost_rate_per_hour` = [value], which is an **assumption** (source: [workbook / default]); it is editable in the UI and echoed in every response that uses it.
- Queue-delay threshold: [rule], fitted on the public data.
- Minimum evidence for variants and SOP-candidate detection: [rule derived from dataset size].
- A faster but unauthorized path is a *candidate*, never automatically labelled beneficial.
- [Any other assumption you made while resolving the recon "open questions"]

## 12. Limitations

- All datasets are synthetic with injected conditions; results do not represent real-world business performance or predictive accuracy.
- Small samples (~125 cases per domain): variants with few cases are tagged "insufficient evidence", and confidence intervals are wide.
- Savings estimates depend on the cost-rate assumption and a replay model that assumes other steps are unchanged.
- Association is not causation; findings flag where to investigate, not why it happened.
- Production use would need validation on real enterprise data, access control, and an ingestion pipeline for live systems.
- [Any known bugs or unfinished parts, listed honestly]

## 13. Contribution and disclosure

**Team roles**

| Member | Role | Contribution |
|---|---|---|
| **Yashvardhan** | Backend and integration lead | Backend and process engine (case reconstruction, conformance, analytics, frozen-baseline design), FastAPI layer, unseen-data pipeline and tests, frontend–backend integration, and overall project assembly (README, setup, packaging) |
| **Mahi Borikar** (1st year) | Frontend | Frontend development: building and refining the user interface and pages in the React app |
| **Krishna Keswani** (1st year) | Frontend | Frontend development: building and refining the user interface and pages in the React app |
| **Archit Adarsh** | Research | Research on process-mining practice, industry evidence and existing solutions that shaped the problem framing and approach |
| **Siddharth Mohan** | Applied process intelligence | Process-mining methodology and domain guidance: how conformance, bottlenecks and deviations should be interpreted and evaluated |

Every member can explain and defend the part they worked on during the technical defence.

**Third-party libraries:** FastAPI, Uvicorn, pandas, NumPy, openpyxl, PM4Py, pytest, [PyTorch], React, Vite, TypeScript, Tailwind CSS, TanStack Query, React Flow, Recharts, openapi-typescript. [Add the rest from `requirements.txt` / `package.json`.]

**AI and tooling disclosure:** Code was developed with AI coding assistance ([Google Antigravity], [Claude for planning and prompt design]). All generated code was reviewed, tested against the released data, and verified by the team. [Describe which parts were AI-assisted and how you verified them.] [If used: Copilot narration uses model `[name]` and never computes figures.]

**Reused code and assets:** [None / list]. The dashboard layout was inspired by a reference dashboard screenshot; no code was copied from it.

**Data:** Only the released synthetic INNOVEDAM workbooks were used. No real employee records or production systems were accessed. Jury files are not included in this repository.

## 14. Repository layout

```
.
├── backend/
│   ├── app/                 # FastAPI routes (thin)
│   ├── engine/              # reconstruct, conformance, analytics, optimize, sop
│   ├── profile.py           # DomainProfile loader
│   └── tests/               # unit, metamorphic and e2e tests
├── frontend/                # React app
├── data/                    # released workbooks (not committed if restricted)
├── docs/                    # RECON.md, CROSSCHECK.md, [ML_VALIDATION.md], UNSEEN_DEBUG.md
├── AGENTS.md                # project rules used during development
└── README.md
```

---

*Built during INNOVEDAM 2026 at Vedam School of Technology, Pune.*