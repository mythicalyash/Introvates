# ML Second Opinion — Validation Report (`Experimental`)

> **Architectural Contract:** The ML Second Opinion sequence autoencoder is strictly **secondary, read-only, and feature-flagged** (`INNOVEDAM_ENABLE_ML_SECOND_OPINION`). It never computes KPIs, bottleneck wait times, conformance classifications (`STANDARD`, `AUTHORIZED_ALTERNATIVE`, `DEVIATING`, `INCOMPLETE`), optimization simulations, or unseen grading metrics. Turning the feature flag off (or calling any benchmark endpoint with the flag on) leaves every benchmark payload **byte-identical** (verified in [`test_ml_second_opinion.py`](file:///Users/mythicalyash/Innovedam2.0/backend/tests/test_ml_second_opinion.py)).

---

## 1. Model Capacity, Architecture & Regularization Justification (`N = 125` Cases / Domain)

Across all four PS-03 public workbooks (`PS03_1_Client_Delivery`, `PS03_2_Procure_to_Pay`, `PS03_3_IT_Incident`, `PS03_4_Employee_Onboarding`), each dataset contains **`N = 125` cases** (`~68–75` public conformant complete traces, vocabulary size `13` including `[PAD, BOS, EOS, UNK]`, max padded sequence length `12`). Training a standard Transformer or large RNN on fewer than 80 short traces immediately overfits.

| Design Choice | Configuration (`SequenceAutoencoderConfig`) | Justification for `N = 125` Public Cases |
|---|---|---|
| **Architecture** | 1-layer Denoising GRU Sequence Autoencoder (`DenoisingSequenceAE`) | Captures sequential ordering, loops, and missing-step transitions (unlike bag-of-activities counts) with ~20–50x fewer parameters than attention blocks. |
| **Parameter Budget** | `emb_dim = 8`, `hidden_dim = 8` (**`1,277` trainable parameters**) | Keeps parameter-to-token ratio compact (`~1.28k` weights over `~500–650` training tokens) so bottleneck compression cannot trivially memorize every rare path. |
| **Vocabulary Isolation** | `[PAD=0, BOS=1, EOS=2, UNK=3]` + sorted public activities only | Domain-agnostic without literals; unseen novel activities map deterministically to `UNK`, raising token NLL without schema changes. |
| **Regularization** | Denoising token mask (`mask_prob = 0.15`), dropout (`0.20`), AdamW (`weight_decay = 1e-3`, `lr = 0.025`), gradient norm clip (`1.0`), early stopping (`patience = 8`, `max_epochs = 60`) | Prevents trivial identity copying on dominant standard paths while converging reliably in **3.11–3.38 s per domain on CPU** (well under the 60 s budget). |
| **Training Scope & Calibration** | Semi-supervised on **public conformant complete traces** (`STANDARD + AUTHORIZED_ALTERNATIVE`, `n = 68..75`) with **5-fold out-of-fold (OOF)** `p90` cutoff calibration | Public datasets already contain `35%–41%` rule-deviating traces; excluding deviations prevents learning structural errors as normal, and OOF `p90` avoids in-sample optimism. |
| **Fit / Apply Strictness** | Seeded (`seed = 42`), frozen `state_dict` + `frozen_threshold` persisted to disk; scored via `eval()` + `torch.no_grad()` | Unseen batches (`1` or `25` cases) never update weights or percentile cutoffs. Same unseen trace receives bit-for-bit identical score regardless of batch size. |

---

## 2. Per-Domain Training Telemetry & Frozen Cutoffs

Measured on CPU (`torch==2.15.0`, seeded `seed=42`) across all 4 PS-03 public workbooks (`n_total_public_cases = 125` per domain):

| Domain | Normal Train Cohort (`n`) | Parameters | CPU Train Time | OOF Normal Median | Frozen `p90` Threshold | Full Final Epochs / Val Loss |
|---|---|---|---|---|---|---|
| `PS03_1_Client_Delivery` | 68 | 1,277 | 3.140 s | 0.020807 | 0.214160 | 60 / 0.059261 |
| `PS03_2_Procure_to_Pay` | 75 | 1,277 | 3.106 s | 0.026619 | 0.214840 | 60 / 0.005628 |
| `PS03_3_IT_Incident` | 72 | 1,277 | 3.376 s | 0.030888 | 0.185693 | 60 / 0.004300 |
| `PS03_4_Employee_Onboarding` | 72 | 1,277 | 3.127 s | 0.006847 | 0.025910 | 56 / 0.090283 |

---

## 3. Rule-vs-ML Overlap & Honest Validation Tables

We compare the frozen autoencoder against two rule-based criteria using **5-fold OOF calibrated flags** (non-normal traces scored by the frozen full model; normal traces scored out-of-fold):
1. **Structural Conformance Deviations (`vs_conformance_deviating`)**: Rule label `conformance == "DEVIATING"`.
2. **All Rule Findings (`vs_all_findings`)**: Rule `conformance == "DEVIATING"` **or** any rule finding (`REWORK_LOOP`, `SKIPPED_MANDATORY_CONTROL`, `QUEUE_DELAY`).

### 3a. 5-Fold OOF Calibrated vs Rule Conformance (`DEVIATING`)

| Domain | Both Flagged | ML-Only | Rules-Only | Both Clean | Precision | Recall | F1 | Jaccard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `PS03_1_Client_Delivery` | 51 | 12 | 0 | 62 | 0.8095 | 1.0000 | 0.8947 | 0.8095 |
| `PS03_2_Procure_to_Pay` | 44 | 13 | 0 | 68 | 0.7719 | 1.0000 | 0.8713 | 0.7719 |
| `PS03_3_IT_Incident` | 49 | 9 | 0 | 67 | 0.8448 | 1.0000 | 0.9159 | 0.8448 |
| `PS03_4_Employee_Onboarding` | 47 | 12 | 0 | 66 | 0.7966 | 1.0000 | 0.8868 | 0.7966 |

### 3b. 5-Fold OOF Calibrated vs All Rule Findings (Including `QUEUE_DELAY`)

| Domain | Both | ML-Only | Rules-Only | Both Clean | Precision | Recall | F1 | Jaccard | Full-Fit `(Both / ML-Only / Rules-Only)` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `PS03_1_Client_Delivery` | 53 | 10 | 28 | 34 | 0.8413 | 0.6543 | 0.7361 | 0.5824 | `53 / 15 / 28` (`P=0.7794, R=0.6543, F1=0.7114`) |
| `PS03_2_Procure_to_Pay` | 46 | 11 | 31 | 37 | 0.8070 | 0.5974 | 0.6866 | 0.5227 | `45 / 5 / 32` (`P=0.9000, R=0.5844, F1=0.7087`) |
| `PS03_3_IT_Incident` | 51 | 7 | 23 | 44 | 0.8793 | 0.6892 | 0.7727 | 0.6296 | `49 / 4 / 25` (`P=0.9245, R=0.6622, F1=0.7717`) |
| `PS03_4_Employee_Onboarding` | 48 | 11 | 28 | 38 | 0.8136 | 0.6316 | 0.7111 | 0.5517 | `50 / 16 / 26` (`P=0.7576, R=0.6579, F1=0.7042`) |

### 3c. Detection Rate by Deterministic Finding Type (OOF Calibrated)

| Domain | `REWORK_LOOP` Recall | `SKIPPED_MANDATORY_CONTROL` Recall | `QUEUE_DELAY` Recall (Co-occurring vs Standalone) |
|---|---|---|---|
| `PS03_1_Client_Delivery` | **100.0%** (`38 / 38`) | **100.0%** (`16 / 16`) | **39.13%** (`18 / 46`) |
| `PS03_2_Procure_to_Pay` | **100.0%** (`35 / 35`) | **100.0%** (`13 / 13`) | **32.61%** (`15 / 46`) |
| `PS03_3_IT_Incident` | **100.0%** (`35 / 35`) | **100.0%** (`22 / 22`) | **43.90%** (`18 / 41`) |
| `PS03_4_Employee_Onboarding` | **100.0%** (`35 / 35`) | **100.0%** (`16 / 16`) | **42.86%** (`21 / 49`) |

---

## 4. Held-Out Unseen Transfer Check (Fit on First 100 Cases -> Frozen Apply on 25 Held-Out Cases)

To test strict fit/apply generalization cleanly without leaking held-out cases into vocabulary construction or percentile calibration, the model was refitted solely on the first `100` sorted cases per domain and applied frozen to the final `25` cases:

| Domain | Held-Out Frozen Cutoff | `vs_DEVIATING` (`Both/ML/Rules/Clean`) | `vs_DEVIATING` F1 | `vs_ALL_FINDINGS` (`Both/ML/Rules/Clean`) | `vs_ALL_FINDINGS` F1 |
|---|---:|---|---:|---|---:|
| `PS03_1_Client_Delivery` | 0.0038 | `11 / 1 / 0 / 13` (`P=0.9167, R=1.0000`) | 0.9565 | `11 / 1 / 8 / 5` (`P=0.9167, R=0.5789`) | 0.7097 |
| `PS03_2_Procure_to_Pay` | 0.0087 | `8 / 1 / 0 / 16` (`P=0.8889, R=1.0000`) | 0.9412 | `9 / 0 / 4 / 12` (`P=1.0000, R=0.6923`) | 0.8182 |
| `PS03_3_IT_Incident` | 0.0032 | `12 / 0 / 0 / 13` (`P=1.0000, R=1.0000`) | 1.0000 | `12 / 0 / 5 / 8` (`P=1.0000, R=0.7059`) | 0.8276 |
| `PS03_4_Employee_Onboarding` | 0.0036 | `10 / 2 / 0 / 13` (`P=0.8333, R=1.0000`) | 0.9091 | `10 / 2 / 6 / 7` (`P=0.8333, R=0.6250`) | 0.7143 |

---

## 5. Documented Failure Modes & Case-Level Evidence

Because [`engine/ml_autoencoder.py`](file:///Users/mythicalyash/Innovedam2.0/backend/engine/ml_autoencoder.py) encodes only discrete **activity names in sequence order**, its strengths and blind spots diverge systematically from timestamp- and SLA-aware benchmark rules:

### Failure Mode A — Pure `QUEUE_DELAY` Blind Spot (`Rules-Only` misses: 23–31 cases/domain)
- **Why it happens:** A trace with clean control flow and a multi-hour inter-step waiting delay has the **exact same activity sequence** as an on-time conformant case. The autoencoder reconstructs it near zero error, missing standalone queue bottlenecks (`QUEUE_DELAY` recall stays between `32.61%` and `43.90%`, occurring only when a structural deviation happens to co-occur in the same trace).
- **Observed examples from 5-fold OOF evaluation:**
  - `PS03_1_Client_Delivery` — `C001`, `C018`, `C019`, `C022` (`conf = STANDARD`, `findings = ['QUEUE_DELAY']` up to 5 waits on `C022`, `recon_error = 0.0191` vs `threshold = 0.214160`, path `['Intake', 'Requirements', 'Design', 'Build', 'QA', 'Client approval', 'Release', 'Handover']`).
  - `PS03_2_Procure_to_Pay` — `C008`, `C014`, `C015` (`conf = STANDARD`, `findings = ['QUEUE_DELAY', ...]`, `recon_error = 0.0024` vs `threshold = 0.214840`) and `C012` (`AUTHORIZED_ALTERNATIVE`, `recon_error = 0.0154`).
  - `PS03_3_IT_Incident` — `C001`, `C005`, `C012`, `C017` (`conf = STANDARD`, `findings = ['QUEUE_DELAY', ...]`, `recon_error = 0.0026` vs `threshold = 0.185693`).
  - `PS03_4_Employee_Onboarding` — `C001`, `C004`, `C010`, `C011` (`conf = STANDARD`, `findings = ['QUEUE_DELAY', ...]`, `recon_error = 0.0221` vs `threshold = 0.025910`).
- **Implication:** ML anomaly scores can **never** replace deterministic wait/delay bottleneck detection.

### Failure Mode B — Truncated `INCOMPLETE` Traces Flagged as Sequence Anomalies (`ML-Only` false alarms)
- **Why it happens:** Deterministic rules classify still-open cases lacking a terminal activity explicitly as `INCOMPLETE` rather than `DEVIATING`. Because the autoencoder expects a complete trace ending in a terminal token before `<EOS>`, a mid-flight stop generates large `<EOS>` token loss (`token_nll` `7.94`–`16.35`).
- **Observed examples:**
  - `PS03_1_Client_Delivery` `C032` (`INCOMPLETE`, path `['Intake', 'Requirements', 'Design']`, `recon_error = 4.1282`, top anomalous step `<EOS>` at pos 4 `token_nll = 16.349`).
  - `PS03_2_Procure_to_Pay` `C007` (`INCOMPLETE`, path `['Request', 'Budget review', 'Supplier selection', 'Purchase order']`, `recon_error = 2.7799`, top step `<EOS>` at pos 5 `token_nll = 13.8828`).
  - `PS03_3_IT_Incident` `C041`, `C066` (`INCOMPLETE`, path `['Report', 'Triage', 'Assign']`, `recon_error = 2.8217`, top step `<EOS>` at pos 4 `token_nll = 11.2841`).
  - `PS03_4_Employee_Onboarding` `C008` (`recon_error = 1.9037`), `C066` (`recon_error = 1.6259`), both `INCOMPLETE`.

### Failure Mode C — Rare `AUTHORIZED_ALTERNATIVE` Branches Under `p90` Tail Cutoff (`ML-Only` under OOF calibration)
- **Why it happens:** Authorized shortcut paths represent only ~11–16 examples inside `N = 125` traces. Under 5-fold OOF splits and a `p90` normal threshold, borderline held-out alternative traces cross the `p90` tail even though full-cohort fitting reduces their loss.
- **Observed examples (OOF `vs_all_findings`):**
  - `PS03_1_Client_Delivery`: `C017`, `C021`, `C035` (`AUTHORIZED_ALTERNATIVE`, `'Expedited design and build'`, `recon_error = 0.2399 > 0.214160`, step 3 `token_nll = 1.9112`, `expected_prob = 0.1479`).
  - `PS03_4_Employee_Onboarding`: `C015`, `C052` (`AUTHORIZED_ALTERNATIVE`, `'Preapproved provisioning'`, `recon_error = 0.2246 > 0.025910`, step 4 `token_nll = 1.7847`, `expected_prob = 0.1679`).
  - `PS03_2_Procure_to_Pay` (`C002`, `C006`, `C010`) & `PS03_3_IT_Incident` (`C049`, `C077`): flagged in OOF calibration when alternative fold capacity shrank, while full-cohort final scores converged to `0.0154` (`PS03_2`) and `0.0129` (`PS03_3`) — demonstrating why out-of-fold validation prevents understated false-alarm rates and why human/rule review takes precedence.

---

## 6. Operational Safeguards & UI Exposure

1. **Zero engine cross-talk:** [`ml_routes.py`](file:///Users/mythicalyash/Innovedam2.0/backend/app/routes/ml_routes.py) exposes ML telemetry strictly on `/api/ml/{status,scores,validation}` (`404 ml_second_opinion_disabled` when flag is off). Existing endpoints (`/api/kpis`, `/api/cases`, `/api/variants`, `/api/deviations`, `/api/bottlenecks`, `/api/process-graph`, `/api/recommendations`, `/api/simulate`, `/api/unseen/run`) omit ML fields completely.
2. **UI Guardrails:** Surfaced strictly under an explicit **`Experimental`** label (`"Experimental: ML second opinion"` toggle defaulting **OFF** on [`Cases.tsx`](file:///Users/mythicalyash/Innovedam2.0/frontend/src/pages/Cases.tsx) and secondary dashed badge in [`CaseDetailDrawer.tsx`](file:///Users/mythicalyash/Innovedam2.0/frontend/src/components/domain/CaseDetailDrawer.tsx)).
3. **Associational Framing:** Elevated reconstruction error indicates only an observed sequence-likelihood pattern relative to historical conformant cohorts (`n = 68–75`) and is associated with — never causal proof of — operational defects.
