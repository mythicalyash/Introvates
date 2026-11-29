# Workspace Rules (`AGENTS.md`)

These non-negotiable rules apply to every future task in this repository across `/backend`, `/frontend`, `/docs`, and tooling.

## Non-Negotiable Principles

1. **No hardcoded data.**
   - Never embed activity names, column names, step counts, thresholds, SLA targets, cost rates, or KPI numbers as literals in application code, tests, or UI.
   - Every value must come from one of three sources:
     - **(a)** The workbook's own rules/README metadata;
     - **(b)** Statistics computed directly from the data; or
     - **(c)** An explicit `Assumption` object that the UI displays and the user can edit.

2. **Domain-agnostic by construction.**
   - The exact same codebase must run across all four PS-03 workbooks (`Client Delivery`, `Procure to Pay`, `IT Incident`, `Employee Onboarding`) and on any unseen cases with zero code changes or domain-specific branches.

3. **Strict fit/apply split.**
   - Baseline statistics are fitted on the public dataset, persisted as versioned artifacts, and applied frozen to new/unseen cases.
   - Never recompute percentiles, z-scores, or reference distributions on a small unseen batch.

4. **Evidence-first findings.**
   - Every finding (deviation, bottleneck, recommendation) must carry the supporting `event_ids`.
   - Every finding and metric must explicitly state its epistemic type: `observed fact`, `computed statistic`, or `assumption`.

5. **Determinism.**
   - Identical inputs (data + assumptions + fitted baseline) must produce byte-identical outputs.
   - Define fixed, deterministic tie-break rules for all sorting/ranking operations and explicitly seed any randomness.

6. **Canonical time representation.**
   - Store and compute all durations in **minutes** (`float`) and all timestamps in **UTC** internally.

7. **Strict architectural layering.**
   - **Benchmark engine:** pure `pandas` functions with zero I/O (no file reads/writes, network calls, or global mutable state).
   - **PM4Py:** process discovery and visual cross-check only; never the source of truth for benchmark metrics.
   - **ML:** secondary signal only; never alters benchmark outputs.

8. **Disciplined engineering process.**
   - Write an implementation plan and align before coding.
   - Test on the real PS-03 data (never mock the dataset).
   - Stop and ask the user whenever a definition, metric, or rule is ambiguous instead of assuming.
   - `git commit` after each completed task.

9. **Never claim causality.**
   - Always frame statistical relationships as `"associated with"` (or equivalent correlational language) and always display the sample size (`n`).

## Repository & Data Hygiene

- `/backend`: FastAPI + Python 3.12 (`pandas`, `pm4py`, `pytest`).
- `/frontend`: Vite + React + TypeScript + Tailwind CSS.
- `/data`: Local PS-03 workbooks and unseen/jury test files (`data/jury/`). **Never commit jury files or raw `.xlsx`/`.xls` workbooks to git.**
- `/docs`: Architecture notes, schema specs, and task documentation.
