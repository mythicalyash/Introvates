# Workbook Reconnaissance (`RECON.md`)

Read-only structural and empirical inspection of the four public PS-03 workbooks in [`data/`](file:///Users/mythicalyash/Innovedam2.0/data/README.md):
- [`PS03_1_Client_Delivery.xlsx`](file:///Users/mythicalyash/Innovedam2.0/data/PS03_1_Client_Delivery.xlsx)
- [`PS03_2_Procure_to_Pay.xlsx`](file:///Users/mythicalyash/Innovedam2.0/data/PS03_2_Procure_to_Pay.xlsx)
- [`PS03_3_IT_Incident.xlsx`](file:///Users/mythicalyash/Innovedam2.0/data/PS03_3_IT_Incident.xlsx)
- [`PS03_4_Employee_Onboarding.xlsx`](file:///Users/mythicalyash/Innovedam2.0/data/PS03_4_Employee_Onboarding.xlsx)

All figures below were measured directly via `openpyxl` and `pandas` (`3.1.1`) on the raw `.xlsx` files.

---

## 1. `PS03_1_Client_Delivery.xlsx`

### 1.1 Sheets & Full `Readme` Tab

- **Sheets (in workbook order):** `Readme` (11 rows × 2 cols, `visible`), `Employees` (31 × 4, `visible`), `Cases` (126 × 8, `visible`), `Event_Log` (2007 × 9, `visible`), `SOP` (16 × 4, `visible`), `Policies` (6 × 2, `visible`).
- **Workbook defined names / cell comments / formulas:** None (`0` defined names, `0` cell comments, `0` formulas, `0` merged ranges).

**Verbatim `Readme` (`Readme!A1:B11`):**

| Row | Column A | Column B |
| :--- | :--- | :--- |
| 1 | `INNOVEDAM 2026 | PS03_1_Client_Delivery` | `SYNTHETIC / PARTICIPANT` |
| 2 | `Purpose` | `Discover actual workflows and queue times; compare with SOP; distinguish approved alternatives and deviations.` |
| 3 | `Data policy` | `Fictional records; no real company or employee data.` |
| 4 | `Time convention` | `ISO local timestamps (IST); durations in minutes.` |
| 5 | `Usage` | `Join using stable IDs; blanks mean unknown or not applicable.` |
| 6 | `Sheet` | `Rows (excluding header)` |
| 7 | `Employees` | `30` |
| 8 | `Cases` | `125` |
| 9 | `Event_Log` | `2006` |
| 10 | `SOP` | `15` |
| 11 | `Policies` | `5` |

### 1.2 `Event_Log` Sheet (`2006` rows × `9` columns)

| Column | Pandas Dtype | Raw OpenPyXL Type / Format | Nulls | Unique | Sample / Distribution |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `event_id` | `str` | `str` / `General` | 0 | 2006 | Format `<case_id>-<step_instance:02d>-<S\|E>` (e.g. `C072-06-S`, `C054-03-E`) |
| `case_id` | `str` | `str` / `General` | 0 | 125 | `C001`–`C125` |
| `activity` | `str` | `str` / `General` | 0 | 9 | See §1.6 |
| `lifecycle` | `str` | `str` / `General` | 0 | 2 | `Start` (`1003`), `Complete` (`1003`) |
| `timestamp` | `str` | `str` / `General` | 0 | 1987 | `'2026-08-01 14:04:00'` to `'2026-10-24 19:20:00'` |
| `actor_id` | `str` | `str` / `General` | 0 | 30 | `A001`–`A030` (100% match `Employees.actor_id`) |
| `department` | `str` | `str` / `General` | 0 | 5 | `Sales` (532), `Design` (522), `Product` (488), `Engineering` (254), `Operations` (210); 0 mismatches vs `Employees.department` |
| `system` | `str` | `str` / `General` | 0 | 3 | `ERP` (694), `Ticketing` (686), `Workflow portal` (626) |
| `step_instance` | `int64` | `int` / `General` | 0 | 10 | `1` (250), `2` (250), `3` (250), `4` (242), `5` (242), `6` (240), `7` (238), `8` (190), `9` (70), `10` (34) |

- **Timestamp format & timezone:** 19-character strings `YYYY-MM-DD HH:MM:SS` stored as plain text (`General`); all `2006` rows end in `:00` seconds; `tzinfo` absent (naive). `Readme!B4` states `ISO local timestamps (IST)`.
- **Row order (shuffled):** Yes — shuffled both globally and within every case. `globally_sorted_by_ts_asc = False` (`990` backward timestamp transitions), `is_grouped_by_case = False` (`1988` contiguous case blocks across `125` cases), `125/125` cases have non-monotonic timestamps in file row order.
- **Duplicates:** `0` exact duplicate rows, `0` duplicate `event_id`, `0` duplicate `(case_id, activity, timestamp)`.
- **Identical-timestamp ties inside a case:** `0` (`timestamp_tie_groups_in_case = 0`).
- **Lifecycle markers:** Uses `lifecycle` (`Start` and `Complete`) paired by `(case_id, step_instance)` (`1003` pairs, every pair has size `2`: `1 Start`, `1 Complete`; `0` unpaired steps, `0` zero/negative processing durations, `0` negative/zero waits, `0` disagreements between `Start` timestamp order and `step_instance` order).

### 1.3 `Cases` Sheet (`125` rows × `8` columns)

| Column | Pandas Dtype | Raw OpenPyXL Type / Format | Nulls | Unique | Values / Range |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `case_id` | `str` | `str` / `General` | 0 | 125 | `C001`–`C125` (`100%` match `Event_Log.case_id`) |
| `priority` | `str` | `str` / `General` | 0 | 3 | `Routine` (89), `High` (24), `Critical` (12) |
| `complexity` | `str` | `str` / `General` | 0 | 3 | `Low` (50), `High` (39), `Medium` (36) |
| `opened_at` | `str` | `str` / `General` | 0 | 124 | `'2026-08-01 11:08:00'` to `'2026-10-23 10:16:00'`; all `:00` seconds |
| `status` | `str` | `str` / `General` | 0 | 2 | `Completed` (119), `In progress` (6) |
| `route_authorization` | `str` | `str` / `General` | 0 | 2 | `Standard` (114), `Approved` (11) |
| `channel` | `str` | `str` / `General` | 0 | 3 | `Portal` (44), `Internal request` (42), `Email` (39) |
| `site` | `str` | `str` / `General` | 0 | 3 | `Remote` (47), `Pune` (44), `Bengaluru` (34) |

- **Outcome / status / ground-truth inspection:** Holds case state `status` (`Completed` vs `In progress`) and route permission `route_authorization` (`Standard` vs `Approved`). Does **not** contain elapsed minutes, longest wait, SLA breach flags, deviation labels, rework flags, or costs.

### 1.4 Rule Locations

- **Standard SOP steps (`SOP!A1:D9`):**

| Row | `A` (`route`) | `B` (`sequence`) | `C` (`activity`) | `D` (`control`) |
| :--- | :--- | ---: | :--- | :--- |
| 2 | `Standard` | 1 | `Intake` | `Required` |
| 3 | `Standard` | 2 | `Requirements` | `Required` |
| 4 | `Standard` | 3 | `Design` | `Required` |
| 5 | `Standard` | 4 | `Build` | `Required` |
| 6 | `Standard` | 5 | `QA` | `Mandatory` |
| 7 | `Standard` | 6 | `Client approval` | `Required` |
| 8 | `Standard` | 7 | `Release` | `Required` |
| 9 | `Standard` | 8 | `Handover` | `Required` |

- **Authorized alternative paths (`SOP!A10:D16` + `Policies!A4:B4`):**

| Row | `A` (`route`) | `B` (`sequence`) | `C` (`activity`) | `D` (`control`) |
| :--- | :--- | ---: | :--- | :--- |
| 10 | `Approved alternative` | 1 | `Intake` | `Required` |
| 11 | `Approved alternative` | 2 | `Requirements` | `Required` |
| 12 | `Approved alternative` | 3 | `Expedited design and build` | `Required` |
| 13 | `Approved alternative` | 4 | `QA` | `Mandatory` |
| 14 | `Approved alternative` | 5 | `Client approval` | `Required` |
| 15 | `Approved alternative` | 6 | `Release` | `Required` |
| 16 | `Approved alternative` | 7 | `Handover` | `Required` |

- **Mandatory controls:** `SOP!C6:D6` (`Standard`, seq 5: `QA` = `Mandatory`) and `SOP!C13:D13` (`Approved alternative`, seq 4: `QA` = `Mandatory`).
- **Policies (`Policies!A1:B6`):**
  - `Policies!A2:B2` (`P1`): `Pair Start and Complete by case_id and step_instance; sort by timestamp.`
  - `Policies!A3:B3` (`P2`): `Waiting time = activity start minus prior activity completion (first: opened_at).`
  - `Policies!A4:B4` (`P3`): `Approved alternative route is valid only if route_authorization=Approved.`
  - `Policies!A5:B5` (`P4`): `Do not treat incomplete cases as completed violations.`
  - `Policies!A6:B6` (`P5`): `Repeated approval or rework needs investigation; not all deviations are violations.`
- **Terminal activities:** **Not defined** explicitly (implicitly `SOP!C9` = `Handover` at `sequence=8` on `Standard`, `SOP!C16` = `Handover` at `sequence=7` on `Approved alternative`).
- **SLAs / targets:** **Not defined**.
- **Cost rates:** **Not defined**.
- **Employees (`Employees!A1:D31`):** `30` actors (`A001`–`A030`) across `Sales`, `Product`, `Design`, `Engineering`, `Operations` (6 each), roles `Associate`, `Specialist`, `Lead` (10 each), sites `Bengaluru`, `Remote`, `Pune` (10 each).

### 1.5 Definitions of `"waiting time"` and `"processing time"`

- **`Readme` tab:** **Missing** (`Readme` does not define either term).
- **Elsewhere in workbook:**
  - `"Waiting time"` is defined in `Policies!A3:B3` (`P2`): `"Waiting time = activity start minus prior activity completion (first: opened_at)."`
  - `"Processing time"` is **not defined** anywhere in the workbook.

### 1.6 Activity Vocabulary & Incomplete Cases

| Activity | Event Rows (`n`) | Paired Step Instances (`n / 2`) | SOP Presence / Control |
| :--- | ---: | ---: | :--- |
| `Client approval` | 282 | 141 | Standard (6), Approved alternative (5) / `Required` |
| `Design` | 262 | 131 | Standard (3) / `Required` |
| `Build` | 254 | 127 | Standard (4) / `Required` |
| `Intake` | 250 | 125 | Standard (1), Approved alternative (1) / `Required` |
| `Requirements` | 250 | 125 | Standard (2), Approved alternative (2) / `Required` |
| `Handover` | 238 | 119 | Standard (8), Approved alternative (7) / `Required` |
| `Release` | 238 | 119 | Standard (7), Approved alternative (6) / `Required` |
| `QA` | 210 | 105 | Standard (5), Approved alternative (4) / `Mandatory` |
| `Expedited design and build` | 22 | 11 | Approved alternative (3) / `Required` |

- **Observed case path breakdown (9 distinct `(status, route_authorization, path)` variants):**
  - `n=57`: `Completed`, `Standard`, exact Standard SOP (`Intake -> Requirements -> Design -> Build -> QA -> Client approval -> Release -> Handover`).
  - `n=18`: `Completed`, `Standard`, repeated `Client approval` (`... -> QA -> Client approval -> Client approval -> Release -> Handover`).
  - `n=17`: `Completed`, `Standard`, reworked `Design -> Build` (`... -> Design -> Build -> Design -> Build -> QA -> ...`).
  - `n=13`: `Completed`, `Standard`, skipped mandatory `QA` (`... -> Build -> Client approval -> Release -> Handover`).
  - `n=11`: `Completed`, `Approved`, exact Approved alternative SOP (`Intake -> Requirements -> Expedited design and build -> QA -> Client approval -> Release -> Handover`).
  - `n=3`: `Completed`, `Standard`, skipped `QA` + repeated `Client approval`.
  - `n=6`: `In progress` (see below).
- **How incomplete cases look (`n=6`):**
  - All `6` (`C032`, `C058`, `C077`, `C082`, `C092`, `C108`) have `Cases.status == "In progress"` and `route_authorization == "Standard"`.
  - Every logged `step_instance` is a complete `(Start, Complete)` pair (`0` mid-step unpaired `Start` events).
  - Prefix lengths: `4` cases end after step 3 (`Design`), `1` ends after step 5 (`QA`), `1` ends after step 6 (`Client approval`). None reach `Handover`. Elapsed minutes from `opened_at` to last `Complete` range `[318.0, 550.0]` vs `[522.0, 2474.0]` for `Completed` cases.

---

## 2. `PS03_2_Procure_to_Pay.xlsx`

### 2.1 Sheets & Full `Readme` Tab

- **Sheets (in workbook order):** `Readme` (11 × 2, `visible`), `Employees` (31 × 4, `visible`), `Cases` (126 × 8, `visible`), `Event_Log` (2023 × 9, `visible`), `SOP` (16 × 4, `visible`), `Policies` (6 × 2, `visible`).
- **Workbook defined names / cell comments / formulas:** None.

**Verbatim `Readme` (`Readme!A1:B11`):**

| Row | Column A | Column B |
| :--- | :--- | :--- |
| 1 | `INNOVEDAM 2026 | PS03_2_Procure_to_Pay` | `SYNTHETIC / PARTICIPANT` |
| 2 | `Purpose` | `Discover actual workflows and queue times; compare with SOP; distinguish approved alternatives and deviations.` |
| 3 | `Data policy` | `Fictional records; no real company or employee data.` |
| 4 | `Time convention` | `ISO local timestamps (IST); durations in minutes.` |
| 5 | `Usage` | `Join using stable IDs; blanks mean unknown or not applicable.` |
| 6 | `Sheet` | `Rows (excluding header)` |
| 7 | `Employees` | `30` |
| 8 | `Cases` | `125` |
| 9 | `Event_Log` | `2022` |
| 10 | `SOP` | `15` |
| 11 | `Policies` | `5` |

### 2.2 `Event_Log` Sheet (`2022` rows × `9` columns)

| Column | Pandas Dtype | Raw OpenPyXL Type / Format | Nulls | Unique | Sample / Distribution |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `event_id` | `str` | `str` / `General` | 0 | 2022 | Format `<case_id>-<step_instance:02d>-<S\|E>` |
| `case_id` | `str` | `str` / `General` | 0 | 125 | `C001`–`C125` |
| `activity` | `str` | `str` / `General` | 0 | 9 | See §2.6 |
| `lifecycle` | `str` | `str` / `General` | 0 | 2 | `Start` (`1011`), `Complete` (`1011`) |
| `timestamp` | `str` | `str` / `General` | 0 | 1999 | `'2026-08-02 11:09:00'` to `'2026-10-24 05:18:00'` |
| `actor_id` | `str` | `str` / `General` | 0 | 30 | `A001`–`A030` (100% match `Employees.actor_id`) |
| `department` | `str` | `str` / `General` | 0 | 5 | `Finance` (524), `Procurement` (522), `Operations` (470), `Warehouse` (258), `Compliance` (248); 0 mismatches vs `Employees.department` |
| `system` | `str` | `str` / `General` | 0 | 3 | `Workflow portal` (726), `Ticketing` (668), `ERP` (628) |
| `step_instance` | `int64` | `int` / `General` | 0 | 10 | `1` (250), `2` (250), `3` (250), `4` (250), `5` (248), `6` (246), `7` (238), `8` (194), `9` (62), `10` (34) |

- **Timestamp format & timezone:** 19-char `YYYY-MM-DD HH:MM:SS` strings (`General`); all `2022` rows end in `:00`; naive (`tzinfo = None`); `Readme!B4` declares `ISO local timestamps (IST)`.
- **Row order (shuffled):** Yes — `globally_sorted_by_ts_asc = False` (`1014` backward steps), `is_grouped_by_case = False` (`2006` contiguous case blocks), `125/125` cases non-monotonic in file row order.
- **Duplicates:** `0` exact duplicate rows, `0` duplicate `event_id`, `0` duplicate `(case_id, activity, timestamp)`.
- **Identical-timestamp ties inside a case:** `0`.
- **Lifecycle markers:** `Start` / `Complete` paired by `(case_id, step_instance)` (`1011` pairs of size `2`; `0` unpaired, `0` neg/zero proc or wait durations, `0` step order disagreements).

### 2.3 `Cases` Sheet (`125` rows × `8` columns)

| Column | Pandas Dtype | Raw OpenPyXL Type / Format | Nulls | Unique | Values / Range |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `case_id` | `str` | `str` / `General` | 0 | 125 | `C001`–`C125` |
| `priority` | `str` | `str` / `General` | 0 | 3 | `Routine` (86), `High` (26), `Critical` (13) |
| `complexity` | `str` | `str` / `General` | 0 | 3 | `High` (44), `Medium` (44), `Low` (37) |
| `opened_at` | `str` | `str` / `General` | 0 | 125 | `'2026-08-02 10:04:00'` to `'2026-10-23 16:40:00'`; all `:00` seconds |
| `status` | `str` | `str` / `General` | 0 | 2 | `Completed` (119), `In progress` (6) |
| `route_authorization` | `str` | `str` / `General` | 0 | 2 | `Standard` (112), `Approved` (13) |
| `channel` | `str` | `str` / `General` | 0 | 3 | `Internal request` (53), `Email` (40), `Portal` (32) |
| `site` | `str` | `str` / `General` | 0 | 3 | `Bengaluru` (51), `Remote` (40), `Pune` (34) |

- **Outcome / status / ground-truth inspection:** Same 8-column schema (`status` + `route_authorization`, no computed KPI/ground-truth labels).

### 2.4 Rule Locations

- **Standard SOP steps (`SOP!A1:D9`):** `1: Request` (`Required`), `2: Budget review` (`Required`), `3: Supplier selection` (`Required`), `4: Purchase order` (`Required`), `5: Goods receipt` (`Required`), `6: Invoice match` (`Mandatory` at `SOP!C7:D7`), `7: Payment approval` (`Required`), `8: Payment` (`Required`).
- **Authorized alternative paths (`SOP!A10:D16` + `Policies!A4:B4`):** Replaces seq `3` & `4` (`Supplier selection`, `Purchase order`) with seq `3: Framework supplier order` (`Required` at `SOP!C12:D12`), followed by `4: Goods receipt` (`Required`), `5: Invoice match` (`Mandatory` at `SOP!C14:D14`), `6: Payment approval` (`Required`), `7: Payment` (`Required`).
- **Mandatory controls:** `SOP!C7:D7` (`Standard`, seq 6: `Invoice match` = `Mandatory`) and `SOP!C14:D14` (`Approved alternative`, seq 5: `Invoice match` = `Mandatory`).
- **Policies (`Policies!A1:B6`):** Verbatim identical to §1.4 (`P1`–`P5`).
- **Terminal activities:** **Not defined** explicitly (implicitly `SOP!C9` / `SOP!C16` = `Payment`).
- **SLAs / targets:** **Not defined**.
- **Cost rates:** **Not defined**.
- **Employees (`Employees!A1:D31`):** `30` actors (`A001`–`A030`) across `Operations`, `Finance`, `Procurement`, `Warehouse`, `Compliance` (6 each), roles `Associate`, `Specialist`, `Lead` (10 each), sites `Bengaluru`, `Remote`, `Pune` (10 each).

### 2.5 Definitions of `"waiting time"` and `"processing time"`

- **`Readme` tab:** **Missing**.
- **Elsewhere in workbook:** `"Waiting time"` in `Policies!A3:B3` (`P2`); `"Processing time"` **not defined**.

### 2.6 Activity Vocabulary & Incomplete Cases

| Activity | Event Rows (`n`) | Paired Step Instances (`n / 2`) | SOP Presence / Control |
| :--- | ---: | ---: | :--- |
| `Payment approval` | 274 | 137 | Standard (7), Approved alternative (6) / `Required` |
| `Purchase order` | 258 | 129 | Standard (4) / `Required` |
| `Supplier selection` | 258 | 129 | Standard (3) / `Required` |
| `Budget review` | 250 | 125 | Standard (2), Approved alternative (2) / `Required` |
| `Request` | 250 | 125 | Standard (1), Approved alternative (1) / `Required` |
| `Goods receipt` | 248 | 124 | Standard (5), Approved alternative (4) / `Required` |
| `Payment` | 238 | 119 | Standard (8), Approved alternative (7) / `Required` |
| `Invoice match` | 220 | 110 | Standard (6), Approved alternative (5) / `Mandatory` |
| `Framework supplier order` | 26 | 13 | Approved alternative (3) / `Required` |

- **Observed case path breakdown (9 variants):** `62` exact `Standard`, `17` reworked `Supplier selection -> Purchase order`, `14` repeated `Payment approval`, `13` exact `Approved alternative` (`route_authorization=Approved`), `9` skipped mandatory `Invoice match`, `4` skipped `Invoice match` + repeated `Payment approval`, `6` `In progress`.
- **How incomplete cases look (`n=6`):** `C007`, `C019`, `C026`, `C033`, `C099`, `C106` — all `status == "In progress"`, `route_authorization == "Standard"`, `0` unpaired `Start` events; `1` ends at step 4 (`Purchase order`), `1` at step 5 (`Goods receipt`), `4` at step 6 (`Invoice match`). Elapsed minutes from `opened_at` to last `Complete`: `[333.0, 1244.0]` vs `[425.0, 2839.0]` for `Completed`.

---

## 3. `PS03_3_IT_Incident.xlsx`

### 3.1 Sheets & Full `Readme` Tab

- **Sheets (in workbook order):** `Readme` (11 × 2, `visible`), `Employees` (31 × 4, `visible`), `Cases` (126 × 8, `visible`), `Event_Log` (1979 × 9, `visible`), `SOP` (16 × 4, `visible`), `Policies` (6 × 2, `visible`).
- **Workbook defined names / cell comments / formulas:** None.

**Verbatim `Readme` (`Readme!A1:B11`):**

| Row | Column A | Column B |
| :--- | :--- | :--- |
| 1 | `INNOVEDAM 2026 | PS03_3_IT_Incident` | `SYNTHETIC / PARTICIPANT` |
| 2 | `Purpose` | `Discover actual workflows and queue times; compare with SOP; distinguish approved alternatives and deviations.` |
| 3 | `Data policy` | `Fictional records; no real company or employee data.` |
| 4 | `Time convention` | `ISO local timestamps (IST); durations in minutes.` |
| 5 | `Usage` | `Join using stable IDs; blanks mean unknown or not applicable.` |
| 6 | `Sheet` | `Rows (excluding header)` |
| 7 | `Employees` | `30` |
| 8 | `Cases` | `125` |
| 9 | `Event_Log` | `1978` |
| 10 | `SOP` | `15` |
| 11 | `Policies` | `5` |

### 3.2 `Event_Log` Sheet (`1978` rows × `9` columns)

| Column | Pandas Dtype | Raw OpenPyXL Type / Format | Nulls | Unique | Sample / Distribution |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `event_id` | `str` | `str` / `General` | 0 | 1978 | Format `<case_id>-<step_instance:02d>-<S\|E>` |
| `case_id` | `str` | `str` / `General` | 0 | 125 | `C001`–`C125` |
| `activity` | `str` | `str` / `General` | 0 | 9 | See §3.6 |
| `lifecycle` | `str` | `str` / `General` | 0 | 2 | `Start` (`989`), `Complete` (`989`) |
| `timestamp` | `str` | `str` / `General` | 0 | 1956 | `'2026-08-02 11:01:00'` to `'2026-10-24 16:34:00'` |
| `actor_id` | `str` | `str` / `General` | 0 | 30 | `A001`–`A030` (100% match `Employees.actor_id`) |
| `department` | `str` | `str` / `General` | 0 | 5 | `Engineering` (542), `SRE` (492), `Support` (448), `Security` (264), `Operations` (232); 0 mismatches vs `Employees.department` |
| `system` | `str` | `str` / `General` | 0 | 3 | `ERP` (670), `Ticketing` (658), `Workflow portal` (650) |
| `step_instance` | `int64` | `int` / `General` | 0 | 10 | `1` (250), `2` (250), `3` (250), `4` (244), `5` (244), `6` (242), `7` (242), `8` (182), `9` (54), `10` (20) |

- **Timestamp format & timezone:** 19-char `YYYY-MM-DD HH:MM:SS` strings (`General`); all `1978` rows end in `:00`; naive (`tzinfo = None`); `Readme!B4` declares `ISO local timestamps (IST)`.
- **Row order (shuffled):** Yes — `globally_sorted_by_ts_asc = False` (`994` backward steps), `is_grouped_by_case = False` (`1964` contiguous case blocks), `125/125` cases non-monotonic in file row order.
- **Duplicates:** `0` exact duplicate rows, `0` duplicate `event_id`, `0` duplicate `(case_id, activity, timestamp)`.
- **Identical-timestamp ties inside a case:** `0`.
- **Lifecycle markers:** `Start` / `Complete` paired by `(case_id, step_instance)` (`989` pairs of size `2`; `0` unpaired, `0` neg/zero proc or wait durations, `0` step order disagreements).

### 3.3 `Cases` Sheet (`125` rows × `8` columns)

| Column | Pandas Dtype | Raw OpenPyXL Type / Format | Nulls | Unique | Values / Range |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `case_id` | `str` | `str` / `General` | 0 | 125 | `C001`–`C125` |
| `priority` | `str` | `str` / `General` | 0 | 3 | `Routine` (78), `High` (36), `Critical` (11) |
| `complexity` | `str` | `str` / `General` | 0 | 3 | `Medium` (48), `Low` (41), `High` (36) |
| `opened_at` | `str` | `str` / `General` | 0 | 125 | `'2026-08-02 09:08:00'` to `'2026-10-23 15:26:00'`; all `:00` seconds |
| `status` | `str` | `str` / `General` | 0 | 2 | `Completed` (121), `In progress` (4) |
| `route_authorization` | `str` | `str` / `General` | 0 | 2 | `Standard` (109), `Approved` (16) |
| `channel` | `str` | `str` / `General` | 0 | 3 | `Email` (46), `Internal request` (42), `Portal` (37) |
| `site` | `str` | `str` / `General` | 0 | 3 | `Remote` (46), `Bengaluru` (41), `Pune` (38) |

- **Outcome / status / ground-truth inspection:** Same 8-column schema (`status` + `route_authorization`, no computed KPI/ground-truth labels).

### 3.4 Rule Locations

- **Standard SOP steps (`SOP!A1:D9`):** `1: Report` (`Required`), `2: Triage` (`Required`), `3: Assign` (`Required`), `4: Diagnose` (`Required`), `5: Mitigate` (`Required`), `6: Validate` (`Mandatory` at `SOP!C7:D7`), `7: Resolve` (`Required`), `8: Postmortem` (`Required`).
- **Authorized alternative paths (`SOP!A10:D16` + `Policies!A4:B4`):** Replaces seq `4` & `5` (`Diagnose`, `Mitigate`) with seq `4: Known issue fast track` (`Required` at `SOP!C13:D13`), followed by `5: Validate` (`Mandatory` at `SOP!C14:D14`), `6: Resolve` (`Required`), `7: Postmortem` (`Required`).
- **Mandatory controls:** `SOP!C7:D7` (`Standard`, seq 6: `Validate` = `Mandatory`) and `SOP!C14:D14` (`Approved alternative`, seq 5: `Validate` = `Mandatory`).
- **Policies (`Policies!A1:B6`):** Verbatim identical to §1.4 (`P1`–`P5`).
- **Terminal activities:** **Not defined** explicitly (implicitly `SOP!C9` / `SOP!C16` = `Postmortem`).
- **SLAs / targets:** **Not defined**.
- **Cost rates:** **Not defined**.
- **Employees (`Employees!A1:D31`):** `30` actors (`A001`–`A030`) across `Support`, `SRE`, `Engineering`, `Security`, `Operations` (6 each), roles `Associate`, `Specialist`, `Lead` (10 each), sites `Bengaluru`, `Remote`, `Pune` (10 each).

### 3.5 Definitions of `"waiting time"` and `"processing time"`

- **`Readme` tab:** **Missing**.
- **Elsewhere in workbook:** `"Waiting time"` in `Policies!A3:B3` (`P2`); `"Processing time"` **not defined**.

### 3.6 Activity Vocabulary & Incomplete Cases

| Activity | Event Rows (`n`) | Paired Step Instances (`n / 2`) | SOP Presence / Control |
| :--- | ---: | ---: | :--- |
| `Assign` | 300 | 150 | Standard (3), Approved alternative (3) / `Required` |
| `Report` | 250 | 125 | Standard (1), Approved alternative (1) / `Required` |
| `Triage` | 250 | 125 | Standard (2), Approved alternative (2) / `Required` |
| `Postmortem` | 242 | 121 | Standard (8), Approved alternative (7) / `Required` |
| `Resolve` | 242 | 121 | Standard (7), Approved alternative (6) / `Required` |
| `Diagnose` | 232 | 116 | Standard (4) / `Required` |
| `Mitigate` | 232 | 116 | Standard (5) / `Required` |
| `Validate` | 198 | 99 | Standard (6), Approved alternative (5) / `Mandatory` |
| `Known issue fast track` | 32 | 16 | Approved alternative (4) / `Required` |

- **Observed case path breakdown (8 variants):** `56` exact `Standard`, `17` repeated `Assign`, `16` exact `Approved alternative` (`route_authorization=Approved`), `14` skipped mandatory `Validate`, `10` reworked `Diagnose -> Mitigate`, `8` repeated `Assign` + skipped `Validate`, `4` `In progress`.
- **How incomplete cases look (`n=4`):** `C041`, `C066`, `C094`, `C098` — all `status == "In progress"`, `route_authorization == "Standard"`, `0` unpaired `Start` events; `3` end at step 3 (`Assign`), `1` ends at step 5 (`Mitigate`). Elapsed minutes from `opened_at` to last `Complete`: `[290.0, 528.0]` vs `[412.0, 2709.0]` for `Completed`.

---

## 4. `PS03_4_Employee_Onboarding.xlsx`

### 4.1 Sheets & Full `Readme` Tab

- **Sheets (in workbook order):** `Readme` (11 × 2, `visible`), `Employees` (31 × 4, `visible`), `Cases` (126 × 8, `visible`), `Event_Log` (1991 × 9, `visible`), `SOP` (16 × 4, `visible`), `Policies` (6 × 2, `visible`).
- **Workbook defined names / cell comments / formulas:** None.

**Verbatim `Readme` (`Readme!A1:B11`):**

| Row | Column A | Column B |
| :--- | :--- | :--- |
| 1 | `INNOVEDAM 2026 | PS03_4_Employee_Onboarding` | `SYNTHETIC / PARTICIPANT` |
| 2 | `Purpose` | `Discover actual workflows and queue times; compare with SOP; distinguish approved alternatives and deviations.` |
| 3 | `Data policy` | `Fictional records; no real company or employee data.` |
| 4 | `Time convention` | `ISO local timestamps (IST); durations in minutes.` |
| 5 | `Usage` | `Join using stable IDs; blanks mean unknown or not applicable.` |
| 6 | `Sheet` | `Rows (excluding header)` |
| 7 | `Employees` | `30` |
| 8 | `Cases` | `125` |
| 9 | `Event_Log` | `1990` |
| 10 | `SOP` | `15` |
| 11 | `Policies` | `5` |

### 4.2 `Event_Log` Sheet (`1990` rows × `9` columns)

| Column | Pandas Dtype | Raw OpenPyXL Type / Format | Nulls | Unique | Sample / Distribution |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `event_id` | `str` | `str` / `General` | 0 | 1990 | Format `<case_id>-<step_instance:02d>-<S\|E>` |
| `case_id` | `str` | `str` / `General` | 0 | 125 | `C001`–`C125` |
| `activity` | `str` | `str` / `General` | 0 | 9 | See §4.6 |
| `lifecycle` | `str` | `str` / `General` | 0 | 2 | `Start` (`995`), `Complete` (`995`) |
| `timestamp` | `str` | `str` / `General` | 0 | 1973 | `'2026-08-01 16:21:00'` to `'2026-10-24 14:15:00'` |
| `actor_id` | `str` | `str` / `General` | 0 | 30 | `A001`–`A030` (100% match `Employees.actor_id`) |
| `department` | `str` | `str` / `General` | 0 | 5 | `Security` (538), `IT` (488), `HR` (460), `Finance` (268), `Operations` (236); 0 mismatches vs `Employees.department` |
| `system` | `str` | `str` / `General` | 0 | 3 | `Workflow portal` (682), `ERP` (676), `Ticketing` (632) |
| `step_instance` | `int64` | `int` / `General` | 0 | 10 | `1` (250), `2` (250), `3` (250), `4` (248), `5` (242), `6` (242), `7` (238), `8` (188), `9` (62), `10` (20) |

- **Timestamp format & timezone:** 19-char `YYYY-MM-DD HH:MM:SS` strings (`General`); all `1990` rows end in `:00`; naive (`tzinfo = None`); `Readme!B4` declares `ISO local timestamps (IST)`.
- **Row order (shuffled):** Yes — `globally_sorted_by_ts_asc = False` (`982` backward steps), `is_grouped_by_case = False` (`1972` contiguous case blocks), `125/125` cases non-monotonic in file row order.
- **Duplicates:** `0` exact duplicate rows, `0` duplicate `event_id`, `0` duplicate `(case_id, activity, timestamp)`.
- **Identical-timestamp ties inside a case:** `0`.
- **Lifecycle markers:** `Start` / `Complete` paired by `(case_id, step_instance)` (`995` pairs of size `2`; `0` unpaired, `0` neg/zero proc or wait durations, `0` step order disagreements).

### 4.3 `Cases` Sheet (`125` rows × `8` columns)

| Column | Pandas Dtype | Raw OpenPyXL Type / Format | Nulls | Unique | Values / Range |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `case_id` | `str` | `str` / `General` | 0 | 125 | `C001`–`C125` |
| `priority` | `str` | `str` / `General` | 0 | 3 | `Routine` (82), `High` (30), `Critical` (13) |
| `complexity` | `str` | `str` / `General` | 0 | 3 | `High` (43), `Low` (41), `Medium` (41) |
| `opened_at` | `str` | `str` / `General` | 0 | 125 | `'2026-08-01 15:57:00'` to `'2026-10-23 14:47:00'`; all `:00` seconds |
| `status` | `str` | `str` / `General` | 0 | 2 | `Completed` (119), `In progress` (6) |
| `route_authorization` | `str` | `str` / `General` | 0 | 2 | `Standard` (112), `Approved` (13) |
| `channel` | `str` | `str` / `General` | 0 | 3 | `Portal` (45), `Internal request` (44), `Email` (36) |
| `site` | `str` | `str` / `General` | 0 | 3 | `Remote` (48), `Bengaluru` (41), `Pune` (36) |

- **Outcome / status / ground-truth inspection:** Same 8-column schema (`status` + `route_authorization`, no computed KPI/ground-truth labels).

### 4.4 Rule Locations

- **Standard SOP steps (`SOP!A1:D9`):** `1: Offer accepted` (`Required`), `2: Identity check` (`Required`), `3: HR setup` (`Required`), `4: Equipment request` (`Required`), `5: Account setup` (`Required`), `6: Security training` (`Mandatory` at `SOP!C7:D7`), `7: Manager review` (`Required`), `8: Activate` (`Required`).
- **Authorized alternative paths (`SOP!A10:D16` + `Policies!A4:B4`):** Replaces seq `4` & `5` (`Equipment request`, `Account setup`) with seq `4: Preapproved provisioning` (`Required` at `SOP!C13:D13`), followed by `5: Security training` (`Mandatory` at `SOP!C14:D14`), `6: Manager review` (`Required`), `7: Activate` (`Required`).
- **Mandatory controls:** `SOP!C7:D7` (`Standard`, seq 6: `Security training` = `Mandatory`) and `SOP!C14:D14` (`Approved alternative`, seq 5: `Security training` = `Mandatory`).
- **Policies (`Policies!A1:B6`):** Verbatim identical to §1.4 (`P1`–`P5`).
- **Terminal activities:** **Not defined** explicitly (implicitly `SOP!C9` / `SOP!C16` = `Activate`).
- **SLAs / targets:** **Not defined**.
- **Cost rates:** **Not defined**.
- **Employees (`Employees!A1:D31`):** `30` actors (`A001`–`A030`) across `HR`, `Security`, `IT`, `Finance`, `Operations` (6 each), roles `Associate`, `Specialist`, `Lead` (10 each), sites `Bengaluru`, `Remote`, `Pune` (10 each).

### 4.5 Definitions of `"waiting time"` and `"processing time"`

- **`Readme` tab:** **Missing**.
- **Elsewhere in workbook:** `"Waiting time"` in `Policies!A3:B3` (`P2`); `"Processing time"` **not defined**.

### 4.6 Activity Vocabulary & Incomplete Cases

| Activity | Event Rows (`n`) | Paired Step Instances (`n / 2`) | SOP Presence / Control |
| :--- | ---: | ---: | :--- |
| `Manager review` | 288 | 144 | Standard (7), Approved alternative (6) / `Required` |
| `HR setup` | 250 | 125 | Standard (3), Approved alternative (3) / `Required` |
| `Identity check` | 250 | 125 | Standard (2), Approved alternative (2) / `Required` |
| `Offer accepted` | 250 | 125 | Standard (1), Approved alternative (1) / `Required` |
| `Equipment request` | 242 | 121 | Standard (4) / `Required` |
| `Activate` | 238 | 119 | Standard (8), Approved alternative (7) / `Required` |
| `Account setup` | 236 | 118 | Standard (5) / `Required` |
| `Security training` | 210 | 105 | Standard (6), Approved alternative (5) / `Mandatory` |
| `Preapproved provisioning` | 26 | 13 | Approved alternative (4) / `Required` |

- **Observed case path breakdown (9 variants):** `59` exact `Standard`, `21` repeated `Manager review`, `13` exact `Approved alternative` (`route_authorization=Approved`), `12` skipped mandatory `Security training`, `10` reworked `Equipment request -> Account setup`, `4` skipped `Security training` + repeated `Manager review`, `6` `In progress`.
- **How incomplete cases look (`n=6`):** `C008`, `C066`, `C069`, `C081`, `C106`, `C110` — all `status == "In progress"`, `route_authorization == "Standard"`, `0` unpaired `Start` events; `1` ends at step 3 (`HR setup`), `3` end at step 4 (`Equipment request`), `2` end at step 6 (`Security training`). Elapsed minutes from `opened_at` to last `Complete`: `[255.0, 667.0]` vs `[490.0, 2989.0]` for `Completed`.

---

## 5. Cross-Domain Schema Comparison

### Identical Across All Four Domains

1. **Sheet structure:** Exactly 6 visible sheets in identical order: `Readme`, `Employees`, `Cases`, `Event_Log`, `SOP`, `Policies`.
2. **Column schemas & types:**
   - `Readme`: `2` columns (`key`, `value` layout across rows `1–11`, rows `2–6` verbatim identical except `Event_Log` row count in `B9` and title in `A1`).
   - `Employees`: `30` rows × `4` columns (`actor_id`, `department`, `role`, `site`); actor IDs `A001`–`A030`, roles (`Associate`, `Specialist`, `Lead`), and sites (`Bengaluru`, `Remote`, `Pune`) are identical.
   - `Cases`: `125` rows × `8` columns (`case_id`, `priority`, `complexity`, `opened_at`, `status`, `route_authorization`, `channel`, `site`), `0` nulls; identical categorical vocabularies for `priority` (`Routine`, `High`, `Critical`), `complexity` (`Low`, `Medium`, `High`), `status` (`Completed`, `In progress`), `route_authorization` (`Standard`, `Approved`), `channel` (`Portal`, `Internal request`, `Email`), `site` (`Bengaluru`, `Pune`, `Remote`).
   - `Event_Log`: `9` columns (`event_id`, `case_id`, `activity`, `lifecycle`, `timestamp`, `actor_id`, `department`, `system`, `step_instance`), `0` nulls; `lifecycle` is always `Start` / `Complete` (50%/50%); `system` is always `ERP` / `Ticketing` / `Workflow portal`.
   - `SOP`: `15` rows × `4` columns (`route`, `sequence`, `activity`, `control`): `8` `Standard` rows (`sequence` 1–8) + `7` `Approved alternative` rows (`sequence` 1–7); every SOP has exactly `1` activity marked `Mandatory` (appearing in both routes) and the rest `Required`.
   - `Policies`: `5` rows × `2` columns (`rule`, `description`) with `P1`–`P5` **character-for-character identical** across all four files.
3. **Data characteristics:** Shuffled `Event_Log` row order across cases and timestamps, naive string timestamps (`YYYY-MM-DD HH:MM:SS` with `:00` seconds, labelled IST in `Readme!B4`), `0` exact duplicates, `0` intra-case timestamp ties, `100%` clean `(case_id, step_instance)` Start/Complete pairing, `0` negative/zero waits or processing times, `100%` of `Approved` cases taking the exact `Approved alternative` path, `0` `In progress` cases marked `Approved`, and neither SLAs nor cost rates defined.

### Differences Across Domains

1. **Row counts (`Event_Log`):** `2006` (`PS03_1`), `2022` (`PS03_2`), `1978` (`PS03_3`), `1990` (`PS03_4`).
2. **Department names (`Employees` & `Event_Log`):** Domain-specific 5-department sets (`Sales`/`Product`/`Design`/`Engineering`/`Operations` vs `Operations`/`Finance`/`Procurement`/`Warehouse`/`Compliance` vs `Support`/`SRE`/`Engineering`/`Security`/`Operations` vs `HR`/`Security`/`IT`/`Finance`/`Operations`).
3. **Activity vocabularies & SOP substitution/control positions:**
   - Each domain has 9 distinct activities (`8` Standard + `1` Approved alternative replacing `2` Standard steps).
   - **Alternative-path substitution position differs:** Replaces Standard steps `3–4` in `PS03_1` & `PS03_2`, vs Standard steps `4–5` in `PS03_3` & `PS03_4`.
   - **Mandatory control position differs:** Standard step `5` / Alt step `4` in `PS03_1` (`QA`), vs Standard step `6` / Alt step `5` in `PS03_2` (`Invoice match`), `PS03_3` (`Validate`), and `PS03_4` (`Security training`).
4. **Case mix & deviation frequencies:** `In progress` counts (`6, 6, 4, 6`), `Approved` counts (`11, 13, 16, 13`), `opened_at` uniqueness (`124` in `PS03_1` vs `125` in `PS03_2..4`), and which exact activities exhibit rework loops vs single-step repetition vs mandatory-step skipping vary per workbook.

---

## Open questions

Every item below can change a computed output (exact ordered activity path, elapsed minutes, longest wait, deviation classification, or baseline statistics) and requires alignment before design/coding:

1. **Elapsed minutes start and end boundaries:** Neither `Readme` nor `Policies` defines `"elapsed minutes"`. For a completed case, is elapsed minutes `last_complete - opened_at` (including initial queue wait per `Policies!P2`) or `last_complete - first_start`?
2. **Incomplete (`In progress`) cases in elapsed minutes and longest wait:** On unseen/jury cases, if a case has `status = "In progress"` (or lacks a terminal activity, or ends mid-step with an unpaired `Start` event), how should `elapsed minutes`, `longest wait`, and `ordered activity path` be computed (and should `In progress` cases be excluded from fitted public baseline percentiles/z-scores)?
3. **Does `"longest wait"` include initial wait (`first_start - opened_at`)?** `Policies!B3` (`P2`) defines waiting time for the first activity using `opened_at`. Should `"longest wait"` consider `(step_1.start - opened_at)` alongside inter-step waits `(step_i.start - step_{i-1}.complete)`, or only inter-step handoff waits?
4. **Processing time definition & overlapping/unpaired steps:** `"Processing time"` is not defined in `Readme` or `Policies`. Confirm whether `processing_time = Complete - Start` per `(case_id, step_instance)`, and specify behavior if an unseen case has overlapping parallel steps (`step_i.start < step_{i-1}.complete` -> negative wait: clamp to `0.0` vs keep negative vs adjust `prev_completion = max(...)`) or an unpaired `Start` without `Complete`.
5. **Timestamp timezone handling (`IST` vs `UTC`):** Raw timestamps are naive strings (`YYYY-MM-DD HH:MM:SS`), while `Readme!B4` says `ISO local timestamps (IST)` and `AGENTS.md` Rule 6 requires `UTC internally`. Should ingestion parse naive timestamps as `Asia/Kolkata` (`+05:30`) and convert to `UTC`, and how should an unseen workbook be handled if `Readme!B4` differs or timestamps carry explicit offsets?
6. **Tie-breaking when identical timestamps occur in a case:** Public data has `0` intra-case ties and `0` disagreements between `Start` timestamp order and `step_instance` order. If unseen/jury data has identical timestamps inside a case (or `Start` timestamps out of `step_instance` order), what is the exact tie-break hierarchy (`(timestamp, step_instance, lifecycle_order, event_id)` vs `(step_instance)` vs something else)?
7. **Granularity of `"exact ordered activity path"`:** Does `"exact ordered activity path"` mean the sequence of paired step instances ordered by `(start_ts, step_instance)` (e.g., `["Intake", "Requirements", ...]`, length ~8), or collapsed consecutive repeats, or raw `Start`+`Complete` event rows?
8. **Terminal activity inference & `Mandatory` vs `Required` severity:** Terminal activities are not explicitly flagged in `SOP` or `Policies`. Should terminal activity be inferred dynamically as the activity at `max(sequence)` per `SOP.route`, and how should missing `Required` vs missing `Mandatory` steps vs repeated steps (`Policies!P5`) be classified?
9. **Handling `Cases.status` & `Cases.route_authorization` on unseen cases:** On unseen/jury cases, will `Cases.status` and `Cases.route_authorization` always be populated, or could `status` be blank (`Readme!B5`: `"blanks mean unknown or not applicable"`)? Also, if `route_authorization == "Approved"` but the case ran the `Standard` path (or is `In progress` prior to the branch step), is it compliant or a deviation?
10. **Absent SLAs, thresholds, and cost rates:** None of the workbooks define SLAs, bottleneck thresholds, or cost rates. Confirm which empirical baseline quantiles (for `AGENTS.md` Rule 3 fit/apply) and user-editable `Assumption` defaults (for `AGENTS.md` Rule 1(c)) are desired.
