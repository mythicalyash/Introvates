# PM4Py Conformance Cross-Check (`CROSSCHECK.md`)

Per `AGENTS.md` Rule 7, PM4Py token-based replay and alignments are run strictly as a
secondary cross-check against the pure-pandas conformance engine; disagreements and
semantic divergences are logged here rather than overwriting either side.

## Summary Across Domains

| Domain | Cases (`n`) | Binary Control-Flow Agreement | Binary Disagreements | Semantic Divergences (`INCOMPLETE` / `QUEUE_DELAY` / TBR-vs-Align) | DFG Exact Match |
| :--- | ---: | ---: | ---: | ---: | :---: |
| `PS03_1_Client_Delivery` | 125 | 125 | 0 | 87 | YES (12 edges / 878 tx) |
| `PS03_2_Procure_to_Pay` | 125 | 125 | 0 | 82 | YES (12 edges / 886 tx) |
| `PS03_3_IT_Incident` | 125 | 125 | 0 | 78 | YES (12 edges / 864 tx) |
| `PS03_4_Employee_Onboarding` | 125 | 125 | 0 | 82 | YES (12 edges / 870 tx) |

## `PS03_1_Client_Delivery` (`PS03_1_Client_Delivery.xlsx`)

- **Total cases (`n`):** 125
- **Binary control-flow agreement (`engine_fit == tbr_fit == align_fit`):** 125
- **Binary control-flow disagreements:** 0
- **Semantic / analytical divergences:** 87

Divergence breakdown: `INCOMPLETE_VS_UNFIT`=6, `TBR_VS_ALIGNMENT_SCORE_GAP`=51, `TIMING_DELAY_ON_FIT_PATH`=30

| Case ID | Category | Engine Conformance | Engine Findings | PM4Py TBR Fit | PM4Py Align Fit | Note |
| :--- | :--- | :--- | :--- | :--- | ---: | :--- |
| `C001` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C005` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C006` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C008` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, QUEUE_DELAY, QUEUE_DELAY | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C009` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C010` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C012` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C013` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C015` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C018` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C019` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C022` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C023` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C024` | `TIMING_DELAY_ON_FIT_PATH` | `AUTHORIZED_ALTERNATIVE` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C025` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C026` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, QUEUE_DELAY | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C027` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C028` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C029` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C031` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C032` | `INCOMPLETE_VS_UNFIT` | `INCOMPLETE` | — | `False` (0.75) | 0.5 | Policy P4: engine marks open prefix INCOMPLETE (excluded from violations); PM4Py scores it unfit due to missing end tokens. |
| `C033` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C036` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C037` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C038` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |

_Showing first 25 of 87 logged divergences for brevity._

## `PS03_2_Procure_to_Pay` (`PS03_2_Procure_to_Pay.xlsx`)

- **Total cases (`n`):** 125
- **Binary control-flow agreement (`engine_fit == tbr_fit == align_fit`):** 125
- **Binary control-flow disagreements:** 0
- **Semantic / analytical divergences:** 82

Divergence breakdown: `INCOMPLETE_VS_UNFIT`=6, `TBR_VS_ALIGNMENT_SCORE_GAP`=44, `TIMING_DELAY_ON_FIT_PATH`=32

| Case ID | Category | Engine Conformance | Engine Findings | PM4Py TBR Fit | PM4Py Align Fit | Note |
| :--- | :--- | :--- | :--- | :--- | ---: | :--- |
| `C001` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C007` | `INCOMPLETE_VS_UNFIT` | `INCOMPLETE` | — | `False` (0.8) | 0.6364 | Policy P4: engine marks open prefix INCOMPLETE (excluded from violations); PM4Py scores it unfit due to missing end tokens. |
| `C008` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C009` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C011` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.7778) | 0.8667 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C012` | `TIMING_DELAY_ON_FIT_PATH` | `AUTHORIZED_ALTERNATIVE` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C013` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C014` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C015` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C017` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C019` | `INCOMPLETE_VS_UNFIT` | `INCOMPLETE` | — | `False` (0.8571) | 0.8462 | Policy P4: engine marks open prefix INCOMPLETE (excluded from violations); PM4Py scores it unfit due to missing end tokens. |
| `C021` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C022` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C024` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C025` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C026` | `INCOMPLETE_VS_UNFIT` | `INCOMPLETE` | — | `False` (0.8333) | 0.75 | Policy P4: engine marks open prefix INCOMPLETE (excluded from violations); PM4Py scores it unfit due to missing end tokens. |
| `C027` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C029` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C031` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C032` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C033` | `INCOMPLETE_VS_UNFIT` | `INCOMPLETE` | — | `False` (0.8571) | 0.8462 | Policy P4: engine marks open prefix INCOMPLETE (excluded from violations); PM4Py scores it unfit due to missing end tokens. |
| `C035` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C036` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C037` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C038` | `TIMING_DELAY_ON_FIT_PATH` | `AUTHORIZED_ALTERNATIVE` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |

_Showing first 25 of 82 logged divergences for brevity._

## `PS03_3_IT_Incident` (`PS03_3_IT_Incident.xlsx`)

- **Total cases (`n`):** 125
- **Binary control-flow agreement (`engine_fit == tbr_fit == align_fit`):** 125
- **Binary control-flow disagreements:** 0
- **Semantic / analytical divergences:** 78

Divergence breakdown: `INCOMPLETE_VS_UNFIT`=4, `TBR_VS_ALIGNMENT_SCORE_GAP`=49, `TIMING_DELAY_ON_FIT_PATH`=25

| Case ID | Category | Engine Conformance | Engine Findings | PM4Py TBR Fit | PM4Py Align Fit | Note |
| :--- | :--- | :--- | :--- | :--- | ---: | :--- |
| `C001` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C002` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, QUEUE_DELAY | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C005` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C007` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, REWORK_LOOP | `False` (0.7778) | 0.8667 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C008` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C009` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C012` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C014` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, QUEUE_DELAY, QUEUE_DELAY | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C017` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C018` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY | `False` (0.7778) | 0.8667 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C019` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C020` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C021` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, REWORK_LOOP | `False` (0.7778) | 0.8667 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C024` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C025` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C026` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C028` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C029` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C030` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C033` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C035` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C037` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, REWORK_LOOP | `False` (0.7778) | 0.8667 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C039` | `TIMING_DELAY_ON_FIT_PATH` | `AUTHORIZED_ALTERNATIVE` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C040` | `TIMING_DELAY_ON_FIT_PATH` | `AUTHORIZED_ALTERNATIVE` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C041` | `INCOMPLETE_VS_UNFIT` | `INCOMPLETE` | — | `False` (0.75) | 0.6 | Policy P4: engine marks open prefix INCOMPLETE (excluded from violations); PM4Py scores it unfit due to missing end tokens. |

_Showing first 25 of 78 logged divergences for brevity._

## `PS03_4_Employee_Onboarding` (`PS03_4_Employee_Onboarding.xlsx`)

- **Total cases (`n`):** 125
- **Binary control-flow agreement (`engine_fit == tbr_fit == align_fit`):** 125
- **Binary control-flow disagreements:** 0
- **Semantic / analytical divergences:** 82

Divergence breakdown: `INCOMPLETE_VS_UNFIT`=6, `TBR_VS_ALIGNMENT_SCORE_GAP`=47, `TIMING_DELAY_ON_FIT_PATH`=29

| Case ID | Category | Engine Conformance | Engine Findings | PM4Py TBR Fit | PM4Py Align Fit | Note |
| :--- | :--- | :--- | :--- | :--- | ---: | :--- |
| `C001` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C002` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, REWORK_LOOP | `False` (0.7778) | 0.8667 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C003` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C004` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C007` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, QUEUE_DELAY | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C008` | `INCOMPLETE_VS_UNFIT` | `INCOMPLETE` | — | `False` (0.8571) | 0.8462 | Policy P4: engine marks open prefix INCOMPLETE (excluded from violations); PM4Py scores it unfit due to missing end tokens. |
| `C009` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C010` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C011` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C013` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, QUEUE_DELAY | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C014` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, QUEUE_DELAY | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C018` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY | `False` (0.7778) | 0.8667 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C019` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP, QUEUE_DELAY | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C020` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL, REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.7778) | 0.8667 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C021` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `False` (0.9091) | 0.8824 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C022` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C023` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C025` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY, QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C026` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C027` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C028` | `TIMING_DELAY_ON_FIT_PATH` | `AUTHORIZED_ALTERNATIVE` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C029` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | SKIPPED_MANDATORY_CONTROL | `False` (0.875) | 0.9286 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C030` | `TBR_VS_ALIGNMENT_SCORE_GAP` | `DEVIATING` | REWORK_LOOP, QUEUE_DELAY, QUEUE_DELAY | `False` (0.9) | 0.9375 | PM4Py TBR and Alignment fitness diverge numerically while engine emits explicit multi-label findings. |
| `C031` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |
| `C033` | `TIMING_DELAY_ON_FIT_PATH` | `STANDARD` | QUEUE_DELAY | `True` (1.0) | 1.0 | Control-flow fits SOP (PM4Py fitness=1.0), but engine flags frozen-baseline QUEUE_DELAY findings. |

_Showing first 25 of 82 logged divergences for brevity._
