# Monthly Financial Forecast Automation: Process Design & Business Rules

**Version:** 0.7 (Draft for discussion)
**Date:** 16 Dec 2026
**Status:** Draft. Thresholds are starting values to calibrate against archived extracts and a parallel run (see §10).

### Decisions log

| # | Question | Answer | Effect on design |
|---|---|---|---|
| Q1 | Sample extract available? | No | Canonical input schema + column-mapping config (§4.5) |
| Q2 | Stable Demand ID across extracts? | Yes | Demand ID is the matching key between cycles |
| Q3 | Compare against last forecast or original plan? | ~~Both~~ Superseded by Q15 | |
| Q4 | Separate budget / PO / contract data? | ~~No~~ Budget superseded by Q17–Q19. No PO/contract data | Procurement status is self-declared by owners (§6.5) |
| Q5 | Deferral handling and no-reply policy? | Asked for a recommendation | Deferred pipeline (§6.8) and "no explanation, no change" policy (§6.9) |
| Q6 | What does the extract hold for past months? | Values for passed months; forecast for current and later months | Demand: only current and later months are used |
| Q7 | Can owners update the source system after a decision? | Yes | Source holds the decision. App checks the next extract; overlay is a safety net (§6.8, R-14) |
| Q8 | Category exceptions to the no-reply defaults? | Asked for a recommendation | Four demand classes with their own defaults (§6.10) |
| Q9 | Archived extracts available? | Yes | Seed history for streak rules (R-07, R-20, R-26) and replay rules (§10) |
| Q10 | When does a month close? | At month end | Extract month = current month (M0). Earlier months closed |
| Q11 | What is in scope? | Rows are **Demand** or **Spend**. The team works on **Demand** rows | Rules run on Demand rows. Spend rows are used **only** for the project budget check (§4.4) |
| Q12 | Does a Demand row carry cost centre, owner or description? | No. **But each row has the Project ID that raised it** | Owner = project manager via a project register (§4.6) |
| Q13 | What happens to a demand row when it turns into spend? | Its value becomes 0 (row stays) | Conversion keeps project consumption the same (demand → spend). Only cancellations free budget (§4.7) |
| Q14 | Were past emails/decisions kept? | Unknown | Calibration via team labelling + 3-cycle parallel run (§10) |
| Q15 | What is the baseline? | **This month's forecast is the baseline for next month** | Rolling baseline. Long-term drift caught through snapshot history (R-07) |
| Q16 | Who owns a demand? | Team knows which **project belongs to which manager** | Project register: Project ID → manager, maintained by the team (§4.6) |
| Q17 | Is there a monthly limit on increases? | **No monthly limit. Must not cross the yearly budget** | Hard rule: no decision may take a project above its yearly budget (§6.5) |
| Q18 | Budget level? | **Per project** | All budget checks are per Project ID |
| Q19 | Budget source? | **Finance file once a year** (Project ID → yearly budget) | Loaded once per FY (§4.4) |
| Q20 | What counts against the budget? | **Spend + remaining demand** | Project consumption = Σ Spend (FY) + Σ remaining Demand |
| Q21 | Do Spend rows carry Project ID? | Yes | Spend is totalled per project from the same extract |
| Q22 | Do Spend rows cover all FY months? | **Yes** (actuals for past months + committed for future months) | All FY months of Spend count against the budget |
| Q23 | Can a project budget change during the year? | **No** (no transfers, no top-ups) | Budget fixed for the FY. A project over budget can only be fixed by reducing, deferring or cancelling **its own** demand. The app proposes a deferral list (§6.5) |
| Q24 | Escalation contact? | **PMO** | PMO is copied at T+4 and handles escalations for all projects |

---

## 1. Purpose

Replace the manual monthly forecast cycle with an automated, auditable process that:

1. Takes in the third-party Excel extract with no manual handling.
2. Compares each **Demand** row with **last month's forecast** (the rolling baseline), and checks each **project** against its **yearly budget**.
3. Puts every demand into a status using **explicit, configurable business rules**, so the logic is no longer a black box.
4. Runs the clarification loop (emails, reminders, escalation, reading replies) with an AI agent.
5. Recommends keep, defer, reduce or reject, and **never lets a project cross its yearly budget**. People approve only the exceptions.
6. Publishes the final demand forecast, which becomes next month's baseline, with commentary and a full audit trail.

**Design principle:** *Deterministic code first, ML where patterns need learning, GenAI/agents only for language and coordination.* Every number and every status is computed by deterministic code. AI never changes an amount.

---

## 2. Current State (As-Is)

```mermaid
flowchart LR
    A[Extract Excel from<br/>3rd-party system] --> B[Manual compare with<br/>previous forecast]
    B --> C[Apply unwritten<br/>business judgement]
    C --> D{OK?}
    D -- Risk / Justify --> E[Manual emails<br/>to project managers]
    E --> F[Read replies,<br/>decide keep / defer]
    D -- OK --> G[Prepare forecast]
    F --> G
```

### Pain points

| # | Pain point | Impact |
|---|---|---|
| P1 | Manual extract and copy-paste | Errors, version confusion, time lost |
| P2 | Manual comparison across many demands and months | Slow, inconsistent, material changes get missed |
| P3 | Business logic is undocumented ("black box") | Depends on a few people, can't be audited, decisions inconsistent |
| P4 | Clarification by ad-hoc email | Replies get lost, no SLA, no tracking |
| P5 | Defer decisions not recorded in a structured way | No history to learn from, can't explain later |
| P6 | Only last month is compared | Slow drift over many months goes unnoticed |
| P7 | Budget position per project is worked out by hand | Overruns spotted late |

---

## 3. Target State (To-Be)

```mermaid
flowchart TD
    S1[1. Ingest, split Demand / Spend, validate<br/>deterministic] --> S2[2. Snapshot, link to last month,<br/>project budget position<br/>deterministic]
    S2 --> S3[3. Variance engine<br/>deterministic]
    S3 --> S4[4. Rules engine: classify each demand<br/>deterministic + config]
    S4 -->|OK| S7
    S4 -->|NEEDS JUSTIFICATION / AT RISK| S5[5. Clarification agent<br/>GenAI + workflow]
    S4 -->|DATA EXCEPTION| DQ[Data steward queue]
    DQ --> S1
    S5 --> S6[6. Decision engine<br/>rules + budget guard + human approval]
    S6 --> S7[7. Forecast build & publish<br/>becomes next month's baseline]
    S7 --> S8[8. Stability feedback]
    S8 -.-> S4
```

### Automation tier per step

| Step | Tier | Why |
|---|---|---|
| 1 Ingest & validate | Deterministic | Fixed format, must be exact |
| 2 Snapshot & budget position | Deterministic | Versioned storage, arithmetic, audit |
| 3 Variance | Deterministic | Arithmetic |
| 4 Classification | Deterministic rules (config-driven) | Must be explainable and auditable |
| 4b Slippage prediction | ML (Phase 4) | Needs labelled history first |
| 5 Clarification | GenAI + agent | Writing emails, reading free-text replies, chasing |
| 6 Decision | Rules recommend, budget guard enforces, human approves above threshold | Financial accountability |
| 7 Commentary | GenAI | Narrative from computed facts |

---

## 4. Data Model

### 4.1 Canonical input schema (no sample yet: the real file is mapped to this, see §4.5)

**Extract (monthly):**

| Field | Required | Notes |
|---|---|---|
| Row type | Yes | `Demand` or `Spend` |
| Demand ID | Yes (Demand rows) | Unique and **confirmed stable** across extracts |
| Project ID | Yes (both row types) | The project that raised the demand / incurred the spend |
| Month columns (FY) | Yes | **Demand rows:** only current and later months are used. A demand that turned into spend shows **0**. **Spend rows:** all FY months (actuals + committed, confirmed) are summed for the budget check |

**Budget file (yearly, from finance):**

| Field | Notes |
|---|---|
| Project ID | Must match the extract |
| FY | e.g. FY27 |
| Yearly budget | One amount per project per FY |
| Load date | Loaded once per FY. The budget doesn't change during the year (Q23). A re-load is only allowed to correct a data error, with finance controller sign-off |

**Project register (maintained by the team, §4.6):**

| Field | Notes |
|---|---|
| Project ID | Key |
| Project manager (email) | Owner of all demands raised under this project |
| Default demand class | A–D (§6.10), inherited by the project's demands |

Escalation for all projects goes to the **PMO** (Q24), set once in config (shared mailbox).

### 4.2 Internal tables

| Table | Purpose |
|---|---|
| `demand_snapshot` | Demand × Month × Cycle. Never overwritten. The published snapshot is the **baseline** for the next cycle |
| `spend_snapshot` | Project × Month × Cycle from Spend rows |
| `project_budget` | Project × FY → yearly budget (fixed for the year; corrections logged) |
| `project_register` | Project → manager, default class |
| `project_position` | Project × Cycle → budget, spend, remaining demand, consumption, headroom, utilisation (§4.4) |
| `demand_profile` | Demand ID → class override, protected flag, approved cap, first-seen cycle |
| `column_mapping` | Maps the source file layout to the canonical schema (§4.5) |
| `rule_result` | Demand × Rule × Cycle → fired?, metrics, severity |
| `case` | One clarification case per project manager per cycle, with SLA timestamps |
| `response` | Structured fields extracted from replies + raw email |
| `decision` | Final decision per demand, who decided, reason code |
| `decision_overlay` | Active decisions applied on top of the raw extract (§6.8) |
| `deferred_pipeline` | Deferred demands with review month, deferral count, reason |
| `deferral_proposal` | Per over-budget project and cycle: the proposed list of demands to defer, and the manager's and controller's responses (§6.5) |
| `audit_log` | Every automated and human action |

### 4.3 Notation used in the rules

Demand sums run over the **open months M0..FYE**. Spend sums run over **all FY months**.

| Symbol | Meaning |
|---|---|
| `M0` | Current month = extract month. Earlier months closed (month-end close) |
| `FYE` | Last month of the financial year |
| `Fc(m)`, `Fp(m)` | Current-cycle and baseline (last published) demand for month *m* |
| `REM_c`, `REM_p` | Σ Fc(m) and Σ Fp(m), m = M0..FYE |
| `LAP` | Fp(M0−1): baseline demand for the month that just closed (§4.7) |
| `raw Δ` | REM_c − REM_p |
| `ΔFY` | Demand change vs baseline, net of slipped lapsed demand (§4.7) |
| `WAM` | Weighted-average month = Σ m·F(m) / Σ F(m). Higher = demand moved later |
| `H` | Snapshot history over the last 6 cycles |
| `S(p)` | Σ Spend for project *p* over all FY months (current extract) |
| `D(p)` | Σ REM_c over all demands of project *p* |
| `BUD(p)` | Yearly budget of project *p* (current version) |
| `CONS(p)` | Consumption = S(p) + D(p) |
| `HR(p)` | Headroom = BUD(p) − CONS(p) |
| `UTIL(p)` | Utilisation = CONS(p) / BUD(p) |

### 4.4 The two lenses: rolling baseline and project budget

**L1: Rolling baseline (confirmed).** Each demand is compared with **last month's published forecast** for the current and later months. The published version (after decisions) is used, so an approved deferral isn't re-flagged next month. A rolling baseline can't see small increases that repeat every month, so the app keeps 6 months of snapshot **history** for R-07, R-20 and R-26. At go-live, the last 6 archived extracts seed it.

**L2: Project yearly budget (confirmed).** Each project's consumption `CONS(p) = S(p) + D(p)` is checked against `BUD(p)`.
- **Spend + remaining demand** counts against the budget (Q20).
- When demand turns into spend, demand drops and spend rises by the same amount, so **consumption stays the same**. Only cancellations, slips beyond FYE and reductions actually free budget.
- **The budget must not be crossed** (Q17). This is enforced as a hard guard in the decision engine (§6.5), not just a flag.
- **The budget is fixed for the year** (Q23): no transfers between projects and no top-ups. A project can only stay within budget by reducing, deferring or cancelling **its own** demand.
- Spend can't be changed by this process. If Spend alone exceeds the budget, the overrun is reported, not fixed (§5 Step 7).

| Lens | Question it answers | Rules driven |
|---|---|---|
| **L1: vs last month** | What changed and why? | R-01, R-02, R-05, R-06, R-07, R-08, R-10, R-12–R-15, R-20, R-21, R-26, R-28 |
| **L2: vs project budget** | Can the project afford it this year? | R-03, R-30, R-31, budget guard, J-02, P-04 |

### 4.5 Column mapping and cycle calendar

When the real file arrives (or its layout changes), only this config changes.

```yaml
source: third_party_forecast
sheet: "Forecast"
header_row: 1
columns:
  row_type:   "Type"          # Demand / Spend
  demand_id:  "Demand No"
  project_id: "Project"
routing:
  Demand: demand_snapshot     # rules engine
  Spend:  spend_snapshot      # budget position only
months:
  layout: wide
  pattern: "^(Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Jan|Feb|Mar)-\\d{2}$"
calendar:
  fy_start_month: Apr
  close_rule: month_end       # extract in Dec → M0 = Dec, Apr..Nov closed
budget_file:
  key: project_id
  amount: "FY Budget"
control_total: { cell: "Summary!B2" }   # optional
```

**Recommended actions now:**
1. Ask the third-party system admin for a **fixed-format scheduled export**.
2. Agree the **budget file format** with finance (Project ID, FY, amount, version date).
3. Build the MVP on a **synthetic dataset** with deliberate edge cases (new, zeroed, reactivated, slipped, duplicate demands; projects near and over budget; unbudgeted projects).
4. When the first real file arrives, write the mapping and reconcile one cycle against the team's manual numbers.

### 4.6 Owners: the project register

Each row carries the **Project ID** that raised it, and the team knows which manager runs each project (Q16). So:

- **Owner of a demand = the project manager** of its Project ID.
- The team builds the **project register** once at go-live (one row per project: manager, default class). This is much smaller than a list of demands.
- **Escalation** for every project goes to the **PMO** (Q24).
- A **new demand** in a known project gets its owner automatically.
- A **new Project ID** goes to a **finance triage queue** once. Finance adds it to the register, and its demands are then routed. Rules still run meanwhile.
- If a project changes manager, the team updates the register. Open cases move to the new manager.

### 4.7 Lapsed and zeroed demand

**Lapsed month.** Each cycle, the month that just closed drops out of the window. Its demand (`LAP`) either turned into spend or **slipped** into later months.

| Case | Interpretation |
|---|---|
| raw Δ ≤ 0 | No increase. Normal decrease logic applies |
| 0 < raw Δ ≤ LAP × 1.05 | LAP **slipped** into later months → *Re-phased (slipped)*, not an increase. ΔFY = 0 |
| raw Δ > LAP × 1.05 | Part slip, part genuine increase. ΔFY = raw Δ − LAP |

**Zeroed or reduced demand (Q13).** A drop is usually a **conversion to spend**. Spend rows now carry Project ID, so the app can check this per project without asking anyone:

- `Demand released(p)` = Σ (REM_p + LAP − REM_c) over the project's demands that went down
- `Spend added(p)` = S(p) this cycle − S(p) last cycle

| Check | Meaning |
|---|---|
| Spend added ≈ demand released (within ±20% or MAT_ABS) | **Converted** to spend. Consumption unchanged. No action |
| Spend added much lower than demand released | Part of the reduction is a **cancellation**. Budget freed. Large ones are confirmed (R-28) |
| Spend added much higher than demand released | **Spend without demand**: money spent that never went through the demand process (J-02) |

A zeroed demand that **comes back** with a value is flagged (R-15).

---

## 5. Process Steps in Detail

### Step 1: Ingest & validate (deterministic)

- **Trigger:** file dropped into a monitored folder or SharePoint, or pulled by API/RPA if possible.
- Apply the column mapping. Route Demand rows to the demand snapshot and Spend rows to the spend snapshot.
- Run data quality rules (§6.1). Check the control total if available.
- Join Project IDs with the project register and the budget file. Unknown projects → finance triage.
- **Output:** validated file → staged. On failure → DATA EXCEPTION queue and a notification to the data steward.

### Step 2: Snapshot, link & budget position (deterministic)

- Unpivot months (Demand × Month, Project × Month). Tag with `cycle_id` (e.g. `FY27-M09`).
- Link each demand to the baseline (last published snapshot) and its history H.
- Compute each project's position: S(p), D(p), CONS(p), HR(p), UTIL(p).

### Step 3: Variance engine (deterministic)

For every demand and project, compute:
- ΔF(m), REM_c, REM_p, LAP, raw Δ, ΔFY (net of slip), WAM shift, last-quarter share.
- Change type (§6.2), slip streak, increase streak, stability metrics (§6.6).
- Conversion check per project (§4.7).

### Step 4: Rules engine (deterministic, config-driven)

Each demand is checked against the rule catalogue (§6). The **final status** is the most severe rule that fired:

> `DATA EXCEPTION` > `AT RISK` > `NEEDS JUSTIFICATION` > `OK`

Every status comes with a **reason list**, e.g.:
`AT RISK: R-30 (project PRJ-221 at 104% of budget, €60k over), R-02 (+€120k vs last month after allowing €40k slipped from Nov)`

| Status | Meaning | Action |
|---|---|---|
| **OK** | Within tolerance and within project budget, or already approved | Auto-accept |
| **NEEDS JUSTIFICATION** | The change may be valid but is material or against policy | Clarification request |
| **AT RISK** | The demand breaks the project budget, or is unlikely to happen as forecast | Clarification request + must be resolved before publish |
| **DATA EXCEPTION** | Data can't be trusted | Fix before classification |

### Step 5: Clarification agent (GenAI + workflow)

1. **Group:** one case per project manager per cycle, listing all their flagged demands **and their projects' budget position**.
2. **Draft:** the LLM writes the email from a template plus the rule reasons. Numbers are inserted from data, not generated. The email links to a **structured reply form**.
3. **Send** through the mail API (e.g. Microsoft Graph) from a shared mailbox.
4. **Monitor** replies. The LLM extracts structured fields (§6.5) and checks completeness. If incomplete, the agent asks a targeted follow-up.
5. **SLA:** reminder at T+2 business days, PMO copied at T+4, default applied at T+5 (§6.9).
6. Everything is logged. A person can compare extracted fields with the raw reply.

### Step 6: Decision engine (rules + budget guard + human-in-loop)

- The decision table (§6.5) gives a **recommendation**: KEEP / KEEP-REDUCED / DEFER / REJECT.
- The **budget guard** then checks the result: no project may end above its budget.
- Auto-applied below the approval threshold. Above it → finance approver queue.
- The project manager is told what to change in the source system (§6.8).

### Step 7: Forecast build & publish

- Published forecast = raw Demand rows + the **decision overlay** (§6.8) for any decision not yet reflected in the source.
- **Publish check:** every project has CONS(p) ≤ BUD(p).
  - If a project is over budget and still has demand, the app applies the **approved deferral list** (§6.5). Without an approved list, that project's publish is blocked until the finance controller approves one. Other projects publish normally.
  - If **Spend alone** exceeds the budget (no demand left to cut), the project is published with an **overrun flag** and reported to the finance controller and PMO. This process can't change spend.
- **The published forecast is locked and becomes next month's baseline.**
- Views: **Committed demand** (official), **Deferred pipeline**, **Unconstrained demand**, and a **project budget table** (budget, spend, demand, headroom, utilisation).
- Outputs: forecast file in the agreed format, dashboard, and a GenAI narrative (top changes, budget risks, deferrals) built **only** from computed facts.

### Step 8: Stability feedback

- Update stability metrics per project manager (§6.6). They feed R-26 and threshold tuning.

---

## 6. Business Rules Catalogue

> All thresholds are **configuration, not code**. Values shown are starting defaults and **must** be calibrated (§10).

### 6.0 Materiality gate (applies to every variance rule)

| Param | Default | Notes |
|---|---|---|
| `MAT_ABS` | 25,000 | Per demand |
| `MAT_PCT` | 10% | |
| `MAT_ABS_PRJ` | 100,000 | Aggregate per project |
| `PCT_FLOOR` | 5,000 | Denominator floor so % isn't inflated on tiny bases |
| `BUD_WARN` | 90% | Utilisation at which a project is "near budget" |

`Material(Δ, base) = |Δ| ≥ MAT_ABS AND |Δ| / max(|base|, PCT_FLOOR) ≥ MAT_PCT`

### 6.1 Data quality rules

| ID | Rule | Condition | Action |
|---|---|---|---|
| DQ-01 | Missing key | Row type or Project ID blank, or Demand ID blank on a Demand row | Block row |
| DQ-02 | Duplicate key | Same Demand ID appears more than once | Block row |
| DQ-03 | Unknown project | Project ID not in the project register | **Route** to finance triage (rules still run) |
| DQ-05 | Demand in a closed month | Demand row has a non-zero value before M0 | Flag. Value ignored |
| DQ-06 | Negative values | Any Demand value < 0, or Spend < 0 without a credit marker | Flag |
| DQ-07 | Control total mismatch | File total ≠ control total | Block file |
| DQ-08 | Disappeared row | Demand ID was in the baseline with REM_p ≥ MAT_ABS and its **row** is missing (not zero) | Flag |
| DQ-09 | Unknown row type | Neither `Demand` nor `Spend` | Block row |
| DQ-10 | Budget file missing | No budget file loaded for the current FY | Budget rules suspended, other rules run. Finance alerted |
| DQ-11 | Project not in budget file | Project has Demand or Spend but no budget line | Treated as budget = 0 → R-03 |
| DQ-12 | Demand ID changed project | A Demand ID's Project ID differs from the baseline | Flag. Both projects' positions are shown |

**Actions:** *Block* removes the row from processing and gives it status DATA EXCEPTION. *Flag* and *Route* don't change the status: the flag is shown and the data steward (or finance triage) is notified.

### 6.2 Change-type classification

| Type | Condition |
|---|---|
| **New** | Demand ID not in the baseline |
| **Zeroed** | REM_c = 0 and REM_p > 0 (usually converted, §4.7) |
| **Completed** | REM_c = 0, REM_p = 0 and LAP > 0 (last month just passed: normal) |
| **Reactivated** | REM_p = 0, LAP = 0 and REM_c > 0 (was zero, now back) |
| **Increased** | Material(ΔFY, REM_p) and ΔFY > 0 (net of slip) |
| **Decreased** | Material(raw Δ, REM_p) and raw Δ < 0 |
| **Re-phased** | Not increased or decreased, but Σ\|ΔF(m)\| is material, or LAP slipped |
| **Minor change** | Something changed, but below materiality (still counts for R-05, R-07, R-31) |
| **Unchanged** | Nothing changed |

For Re-phased demands, the **direction** comes from the WAM shift: *Slipped* (later) or *Pulled forward* (earlier).

### 6.3 Rules → NEEDS JUSTIFICATION

| ID | Rule | Condition (default) | Rationale |
|---|---|---|---|
| R-01 | New material demand | Type = New AND REM_c ≥ MAT_ABS | Unplanned demand needs a business case |
| R-02 | Material increase | Type = Increased | Scope or price change needs explaining |
| R-05 | Project aggregate drift | Σ of **below-threshold** increases (0 < ΔFY < MAT_ABS) across one project ≥ MAT_ABS_PRJ. Fires on each contributing demand | Many small increases that add up |
| R-06 | Pulled-forward demand | Re-phased AND Pulled forward AND moved amount ≥ MAT_ABS | Earlier timing needs a reason |
| R-07 | Creeping increase *(history)* | ΔFY > 0 in ≥ 3 of the last 4 cycles AND Σ ΔFY over those cycles ≥ MAT_ABS | Small monthly steps the rolling baseline can't see |
| R-08 | Discretionary demand increase | Class = C (§6.10) AND ΔFY ≥ 50% of MAT_ABS | Lower threshold for discretionary demand |
| R-10 | Late-year new demand | Type = New AND M0 is within the last 3 months of FY | Low chance of delivery, possible use-it-or-lose-it |
| R-12 | Possible duplicate | Same project AND another active demand with the same non-zero months and values within ±2% | Double counting |
| R-13 | Deferred demand re-entry | A deferred demand shows demand **earlier** than its approved review month | Deferral bypassed in the source |
| R-14 | Decision not applied in source | Σ\|extract − decided\| > 5% of the decided total. The **decided** value is used for all other rules, so the demand isn't flagged again for the same change | Overlay keeps the forecast right; agent reminds the manager |
| R-15 | Reactivated demand | Type = Reactivated AND REM_c ≥ MAT_ABS | A converted or cancelled demand shouldn't come back without a reason |
| R-28 | Large unexplained reduction | Demand fell by ≥ 2 × MAT_ABS (REM_p − REM_c) AND the project's spend added is lower than its demand released by more than max(20% of released, MAT_ABS) (§4.7) | Short confirmation: cancelled, or data error? |
| R-31 | Increase in a near-budget project | UTIL(p) ≥ BUD_WARN AND (ΔFY ≥ 50% of MAT_ABS, or type = New / Reactivated) | Little room left. Every increase needs a reason |

### 6.4 Rules → AT RISK

| ID | Rule | Condition (default) | Rationale |
|---|---|---|---|
| R-03 | Unbudgeted project | BUD(p) = 0 or missing AND demand REM_c > 0 | Any demand crosses a budget of zero |
| R-30 | **Project budget breach** | CONS(p) > BUD(p) AND this demand added to consumption this cycle (ΔFY > 0, or type = New / Reactivated) | **The yearly budget must not be crossed.** Must be resolved before publish |
| R-20 | Serial slippage *(history)* | Demand slipped in ≥ 2 consecutive cycles | Chronic slippage predicts non-delivery |
| R-21 | Hockey stick / back-loading | M0 before the last quarter AND ≥ 40% of REM_c in the last quarter AND that share rose **≥ 20 percentage points** vs baseline AND the amount added to the last quarter ≥ MAT_ABS | Unlikely to land, or year-end flush. The "rise" test matters late in the year, when the last quarter is most of the remaining window anyway |
| R-24 | Approved cap exceeded | REM_c > value approved in an earlier decision (+5%) | Beyond what was justified and agreed |
| R-26 | Unstable project manager *(history)* | Demand changed this cycle AND the manager's slip rate > 30% or volatility > 50% over the last 6 cycles (§6.6) AND REM_c ≥ MAT_ABS | History says the forecasts don't hold |

> **Which demands R-30 flags:** only the demands that *added* to the project's consumption this cycle (ΔFY > 0, New, Reactivated). Unchanged demands aren't blamed for an existing breach. If a project is over budget with no new increases (e.g. spend came in higher), project alert J-01 goes to the manager, PMO and finance controller, with a **proposed deferral list** (§6.5).

> **No PO/contract data:** procurement status is **self-declared** in the reply form. For changes above 4 × MAT_ABS a PO or contract reference is mandatory, and finance spot-checks a sample.

### 6.4b Project and portfolio alerts (not per demand)

| ID | Alert | Condition (default) | To |
|---|---|---|---|
| J-01 | Project over budget, no new demand | CONS(p) > BUD(p) and no demand in it added to consumption this cycle | Project manager + PMO + finance controller, with a proposed deferral list |
| J-02 | Spend without demand | Spend added(p) − Demand released(p) ≥ MAT_ABS (§4.7) | Finance business partner |
| P-01 | Portfolio growth | Σ ΔFY across all demands ≥ 5% of Σ REM_p | Finance controller |
| P-02 | Flag overload | > 25% of demands flagged (also triggers the circuit breaker, §9) | Finance lead |
| P-03 | Year-end bunching | Portfolio last-quarter share of REM_c rose ≥ 10 percentage points vs baseline | Finance controller |
| P-04 | Budget summary | Number and total of projects above BUD_WARN and above 100% | Finance controller, every cycle |

### 6.5 Decision rules (after clarification)

**Structured reply fields** per flagged demand:

| Field | Values |
|---|---|
| Reason code | Regulatory / Contractual commitment / Business-critical / Revenue-enabling / Efficiency / Nice-to-have / Timing change / Error correction |
| PO / contract status *(self-declared)* | Raised / In procurement / Not started. Reference mandatory if Raised and change > 4 × MAT_ABS |
| Expected month(s) | Month(s) |
| Confidence | High (> 80%) / Medium (50–80%) / Low (< 50%) |
| Impact if deferred | Free text + severity (High/Med/Low) |
| Funding offset | Yes, reduce demand X **in the same project** / No |
| For R-28 only | Cancelled / Data error |
| Demand class *(only if different from the project default)* | A / B / C / D (§6.10) |

**Budget headroom** comes from the project position: `HR(p) = BUD(p) − CONS(p)` before this cycle's increases are accepted. There is **no monthly limit** (Q17). The only limit is the yearly project budget.

**Decision table** (top-down, first match wins). *"Fits"* means accepting the increase keeps CONS(p) ≤ BUD(p).

| # | Condition | Recommendation |
|---|---|---|
| D-01 | Reason = Error correction, confirmed | KEEP (corrected value), if it fits. Otherwise go to D-06 |
| D-02 | Funding offset = Yes AND offset demand in the same project confirmed reduced | KEEP (net effect on budget ≤ 0) |
| D-03 | Reason = Timing change within FY AND Confidence ≠ Low | KEEP, re-phase (budget effect is zero) |
| D-04 | Fits AND Reason ∈ {Regulatory, Contractual commitment} AND PO/contract = Raised | KEEP, record approved value as a cap (R-24) |
| D-05 | Fits AND Confidence ≠ Low | KEEP |
| D-06 | Doesn't fit AND Reason ∈ {Regulatory, Contractual, Business-critical, Revenue-enabling} | KEEP-REDUCED to headroom. For the remainder, the manager may name **other demands in the same project** to cut or defer. Otherwise the remainder is DEFERRED to next FY |
| D-07 | Confidence = Low OR PO status = Not started with demand ≤ 2 months away | DEFER to pipeline, review in stated month + 2 (§6.8) |
| D-08 | Doesn't fit AND Reason ∈ {Efficiency, Nice-to-have} | DEFER to next-FY planning list (§6.8) |
| D-09 | No reply after reminders + escalation (T+5) | Apply the no-response policy (§6.9, §6.10) |
| D-10 | Anything else | Route to approver |

**Budget guard (hard rule, applies after every recommendation and every human override):**
- No decision may leave a project with CONS(p) > BUD(p).
- An approver **cannot** override this, and the budget can't be changed during the year (Q23). The only way to accept a demand that doesn't fit is to reduce, defer or cancel **other demands in the same project**.

**Proposed deferral list (for any project over budget).** The app builds the list deterministically, so nobody has to work it out by hand:
1. `Excess = CONS(p) − BUD(p)`.
2. Candidates = the project's demands that are **not** Class A, Protected or capped (D-04). Sort them so the easiest to give up come first:
   1. Demands already *Unconfirmed* or flagged for serial slippage (R-20)
   2. Reason = Nice-to-have, then Efficiency
   3. Confidence = Low
   4. Latest expected month first (easiest to move to next FY)
3. Take demands from the top until Excess is covered. The last one is reduced only by the amount still needed.
4. The proposed demands are **deferred to next FY** (only a move out of the FY frees this year's budget).
5. The project manager can **accept or swap** demands, as long as the same amount is covered. The finance controller approves the final list. PMO is informed.
6. If the candidates can't cover the Excess (only Class A or Protected demand left), the case goes to the finance controller and PMO to decide.

**Priority when several demands in the same project compete for headroom:** rank by reason (Regulatory > Contractual > Revenue-enabling > Business-critical > Efficiency > Nice-to-have), then confidence, then earliest month. Fund in that order until headroom runs out. The rest are KEEP-REDUCED or DEFER.

**Approval thresholds:**

| Value of change | Approver |
|---|---|
| < MAT_ABS and fits | Auto-apply |
| MAT_ABS to 4 × MAT_ABS | Finance business partner |
| > 4 × MAT_ABS, any REJECT, any deferral list for an over-budget project | Finance controller |

### 6.6 Stability metrics (feed R-26)

No actuals are linked to individual demands, so forecast *accuracy* per demand can't be measured. Forecast *stability* is measured per project manager over the last 6 cycles instead:

| Metric | Formula | Meaning |
|---|---|---|
| **Slip rate** | Σ value slipped later (incl. slipped LAP) / average REM_p | How much demand keeps moving out |
| **Volatility** | Σ \|ΔF(m)\| over all months and cycles / Σ REM_p | How much the numbers move each month |
| **Change frequency** | % of demands with a material change per cycle | How often things change |
| **Non-response rate** | % of cases reaching T+5 without a reply | Engagement |

At project level, Spend rows also allow a simple **realisation check**: projected FY consumption at the start of the year vs at year end. This is shown on the scorecard.

### 6.7 Example rule configuration (YAML)

```yaml
materiality:
  default: { abs: 25000, pct: 0.10, project_abs: 100000, pct_floor: 5000, budget_warn: 0.90 }

rules:
  - id: R-30
    name: Project budget breach
    status: AT_RISK
    scope: demand
    when: "project.cons > project.budget and change_type in ['New','Increased','Reactivated']"
    explain: "Project {project_id} at {project.util:.0%} of budget ({project.cons - project.budget:,.0f} over)"

  - id: R-07
    name: Creeping increase
    status: NEEDS_JUSTIFICATION
    params: { window: 4, min_increases: 3 }
    when: "count_increases(history, params.window) >= params.min_increases and sum_dFY(history, params.window) >= materiality.abs"
    explain: "Increased in {n_inc} of the last {window} months, +{sum_dFY:,.0f} in total"

guards:
  - id: BUDGET_GUARD
    applies_to: [recommendation, override, publish]
    rule: "for each project: cons_after_decisions <= budget_fy"
    on_fail: propose_deferral_list     # block publish for that project until approved
    exception: "spend_fy > budget_fy and remaining_demand == 0 → publish with overrun flag"
```

Each rule has: ID, version, owner, effective-from date, and a test case set. Rule changes go through approval, the same as code.

### 6.8 Deferral handling (recommended)

**Principle:** a deferral takes the demand out of the committed forecast without losing it.

**Budget effect:** a deferral **within the FY** removes the demand from committed consumption now, but it must fit the project's headroom again when reactivated. A deferral to **next FY** frees budget this year.

| Situation | Destination |
|---|---|
| Still needed this FY, realistic month ≤ FYE − 1, confidence ≥ Medium | **Deferred pipeline: in-year**, with a review month |
| Month falls beyond FYE, doesn't fit budget and Reason = Nice-to-have/Efficiency, or picked by a proposed deferral list | **Next-FY planning list** (input to next year's budget) |
| Manager confirms it is no longer needed | **Cancelled** (kept for audit; frees budget) |

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Deferred: D-06 / D-07 / D-08 / approver
    Deferred --> ReviewDue: review month reached
    ReviewDue --> Active: manager confirms ready AND fits budget
    ReviewDue --> Deferred: re-defer (count + 1)
    ReviewDue --> CancelProposed: deferral count = 2
    CancelProposed --> Cancelled: manager confirms
    CancelProposed --> Approver: manager objects
    Deferred --> NextFY: review month > FYE
    Approver --> Active
    Approver --> Cancelled
```

**Rules:**
1. **Review trigger:** when M0 reaches the review month (or M0 + 1), the agent asks the manager "still needed? ready? when?". The reply goes through the decision table and budget guard again.
2. **Re-deferral limit:** after 2 re-deferrals the system proposes cancellation.
3. **Approval:** the same thresholds as §6.5 apply.
4. **Source system holds the decision (confirmed):** after each decision, the agent tells the manager exactly what to change in the third-party system (demand ID, months, amounts), with a deadline of the **day before the next extract**.
5. **Check in the next extract:** matches → decision closed. Doesn't match → R-14 fires, the app still publishes the **decided** value, and the agent reminds the manager. After 2 cycles, escalate. Demand appears *earlier* than agreed → R-13.
6. Because the **published** forecast is next month's baseline, a correctly applied deferral shows as *Unchanged* next month.
7. **Next-FY planning list** is handed to finance as input for next year's budget file.

### 6.9 No-response policy (recommended)

**Principle: "no explanation, no change".** An unexplained increase is never accepted automatically, agreed demand is never silently dropped, and **no default can take a project over budget**.

| Day (business days) | Action |
|---|---|
| T+0 | Clarification email + form sent to project manager |
| T+2 | Reminder |
| T+4 | Second reminder, PMO copied |
| T+5 | Default applied (below). Manager and PMO told what was applied and how to reverse it |

**Standard default at T+5** (applies in full to Classes C and D; Classes A and B are softer, §6.10):

| Change type / rule | Default when no reply | Why |
|---|---|---|
| **New** (R-01, R-10) | Not added to committed forecast. Pipeline as *Awaiting justification* | Unjustified new demand stays out |
| **Increased** (R-02, R-05, R-07, R-08, R-31) | **Hold at baseline** Fp. Increase → pipeline as *Awaiting justification* | Keeps what was agreed |
| **Reactivated** (R-15) | Keep at 0. Pipeline as *Awaiting justification* | Same as new |
| **Budget breach** (R-30, R-03) | **Hold at baseline.** If the project is still over budget, the proposed deferral list (§6.5) goes to the finance controller for approval | Budget must not be crossed and can't be changed |
| **Pulled forward** (R-06) | Keep baseline phasing | Earlier timing needs a reason |
| **Slipped** | Accept the slip | Conservative |
| **Unexplained reduction** (R-28) | Accept the reduction | Conservative: frees budget |
| **AT RISK, otherwise unchanged** (R-20, R-21, R-26) | Keep value, tag *Unconfirmed*. Two *Unconfirmed* cycles in a row → deferred pipeline | One cycle of grace |
| **Data exception** | Exclude row, use baseline value, notify data steward | Don't publish untrusted numbers |

**Other rules:**
- **Late replies** are accepted until the publish cut-off. After that, they apply next cycle.
- Each manager's non-response rate is reported monthly (§6.6).

### 6.10 Demand classes: exceptions to the no-reply defaults (recommended)

One "hold" rule for every demand would understate demand the company **will have to fund anyway** (statutory, contracted). Classes are set **per project** in the register (default for all its demands), with an optional override per demand.

| Class | Typical demands | No-reply default at T+5 | Escalate to |
|---|---|---|---|
| **A: Committed / non-discretionary** | Statutory, regulatory, tax, contracted renewals, leases, insurance | **Keep as submitted** if it fits the budget, tagged *Accepted, unverified*. Finance reviews after publishing | Finance business partner (info only) |
| **B: Run-the-business** | Recurring operational needs: support, maintenance, hosting, consumables | **Accept increases up to 10% of REM_p** (max MAT_ABS) if it fits the budget. Hold any excess | PMO |
| **C: Discretionary** | Consulting, contractors, travel, events, marketing, training | **Standard policy** (§6.9) | PMO |
| **D: Change / capex** | Change initiatives, implementations, capex | **Standard policy** (§6.9). Serial slippage (R-20) with no reply → defer | PMO |

**Overrides that apply whatever the class:**

| Override | Rule |
|---|---|
| **Budget guard** | No default may take a project over budget. Class A included: if it doesn't fit, it goes to the finance controller |
| **Too big to default** | Any change > 4 × MAT_ABS never gets an automatic default. Straight to the finance controller |
| **Protected demand** | Finance can mark single demands *Protected*. Kept as submitted (within budget), like Class A |
| **Year-end window** | In the last 2 months of FY, new Class C demand is never accepted without a reply |
| **Unconfirmed class** | Treated as Class C |

### 6.11 Retired rules (kept for traceability)

| ID | Was | Why retired |
|---|---|---|
| DQ-04 | Restated actuals | Not needed: actuals per demand aren't used |
| R-04 | Drift vs fixed baseline | No fixed baseline (Q15). Covered by R-07 and the project budget |
| R-09 | Run-rate jump | Needed actuals per demand |
| R-11 | Capex/Opex mismatch | No category field |
| R-22 | Realisation gap | Needed actuals per demand. Project-level conversion check (§4.7) covers part of it |
| R-23 | Never started | Needed actuals per demand. Partly covered by R-20 |
| R-25 | Cost-centre drift | No cost centre. Replaced by R-05 (project) and R-30 (budget) |
| R-27 | Contract ending | No contract data |
| — | Release pool (v0.5) | Replaced by project budget headroom (Q17–Q20) |
| — | Budget transfers and donor suggestions (v0.6) | Budget can't change during the year (Q23). Replaced by the proposed deferral list (§6.5) |

---

## 7. Use of Generative & Agentic AI

### 7.1 Where AI is used and where it is not

| Use | Tier | Guardrail |
|---|---|---|
| Drafting clarification emails | GenAI | Numbers inserted from data by template. LLM writes only the wording |
| Extracting structured fields from replies | GenAI | Schema-constrained output. Low confidence → human review. Raw reply always kept |
| Follow-up questions when a reply is incomplete | Agent | Max 2 automatic follow-ups, then human |
| Judging justification quality (vague vs specific) | GenAI | Advisory score only. Doesn't change status |
| Explaining a proposed deferral list to the project manager | GenAI | The list is built by deterministic rules (§6.5); the LLM only writes the explanation |
| Forecast pack narrative | GenAI | Generated only from computed facts. Every number traceable |
| "Ask the forecast" Q&A for finance users | GenAI + SQL tools | Read-only |
| Slippage prediction, threshold optimisation | ML (Phase 4) | Needs 12+ months of labelled history |
| Variance maths, budget position, status, decisions, budget guard | **Deterministic only** | AI never sets an amount or a final status |

### 7.2 Clarification agent: tools and loop

```mermaid
sequenceDiagram
    participant RE as Rules Engine
    participant AG as Clarification Agent
    participant M as Mail API
    participant O as Project Manager
    participant DE as Decision Engine
    RE->>AG: Flagged demands + project budget position, per manager
    AG->>M: Send email (template + LLM wording + form link)
    O-->>M: Reply / form submission
    M->>AG: New message
    AG->>AG: Extract fields (schema), check completeness
    alt incomplete
        AG->>M: Targeted follow-up question
    else complete
        AG->>DE: Structured response
    end
    Note over AG: T+2 reminder, T+4 PMO copied, T+5 default (§6.9)
    DE->>AG: Decision (after budget guard)
    AG->>M: Tell manager what to update in the source system
```

**Agent tools:** `get_case`, `send_email`, `read_replies`, `extract_response`, `update_case_status`, `escalate`, `submit_to_decision_engine`, `notify_source_update`. The agent **cannot** call decision, budget or forecast-write functions directly.

**Recommendation:** use a structured form (Microsoft Forms, Power Apps, or a web form) as the main reply channel. Keep LLM email parsing for free-text replies.

---

## 8. Solution Architecture (logical)

```mermaid
flowchart LR
    subgraph Sources
      X[3rd-party extract<br/>Demand + Spend rows]
      AR[Archived extracts]
      BF[Budget file<br/>per project, yearly]
      PR[Project register<br/>project → manager]
    end
    subgraph Platform
      ING[Ingestion, routing & DQ]
      DB[(Snapshots, budget,<br/>published = next baseline)]
      VAR[Variance & budget position]
      RUL[Rules engine<br/>YAML config]
      WF[Workflow & case mgmt]
      AI[LLM service<br/>drafting / extraction]
      DEC[Decision engine<br/>+ budget guard]
      PUB[Forecast builder]
    end
    subgraph Users
      UI[Finance dashboard,<br/>triage & approval queues]
      MAIL[Email / Teams]
    end
    X & AR & BF & PR --> ING --> DB --> VAR --> RUL --> WF
    WF <--> AI
    WF <--> MAIL
    WF --> DEC --> PUB --> DB
    UI <--> WF
    UI <--> DB
```

| Layer | Microsoft-centric option | Open / cloud-agnostic option |
|---|---|---|
| Ingestion | Power Automate / Azure Data Factory | Python + Airflow / Prefect |
| Storage | Azure SQL / Fabric | PostgreSQL |
| Rules engine | Python service with YAML rules | Same, or a decision engine such as GoRules / Drools |
| Workflow & UI | Power Apps + Power Automate | FastAPI + React, or Streamlit for MVP |
| Mail | Microsoft Graph API | Graph / Gmail API |
| LLM | Azure OpenAI / Claude via Bedrock or Vertex | Claude API |
| Reporting | Power BI | Power BI / Superset |

**Non-functional:** role-based access (managers see only their projects), audit log of every action, financial data kept in the client's tenant, idempotent re-runs per cycle, re-processing allowed when a corrected extract or budget correction arrives.

---

## 9. Exception Handling & Controls

| Scenario | Handling |
|---|---|
| Corrected extract uploaded mid-cycle | New snapshot version. Rules re-run. Managers told only about changed demands |
| Budget file correction (data error only) | Re-loaded with finance controller sign-off. Budget rules re-run. Correction logged and shown in the forecast pack |
| New Project ID | Finance triage queue (§4.6). Rules still run; email waits for manager assignment |
| Project changes manager | Team updates the register. Open cases move to the new manager |
| Manager on leave | Send to PMO |
| Manager disputes the flag | "Dispute" reason code → straight to finance partner |
| LLM extraction confidence low | Human review queue, raw email shown next to extracted fields |
| Too many flags (> 25% of demands, P-02) | Circuit breaker: pause emails, alert the finance lead to check thresholds |
| Publish deadline with a project still over budget | Apply the approved deferral list. Without approval, publish is blocked for that project only. Spend-only overrun → publish with overrun flag |
| Publish deadline with open cases (within budget) | Apply no-response defaults (§6.9, §6.10). List open items in the pack |
| First cycle after go-live | Load the last 6 archived extracts (history + baseline), the budget file and the project register |

---

## 10. Making the "Black Box" Explicit: Discovery & Calibration

The rules above are a **hypothesis** of what the team does today. Past emails and decisions may not exist (Q14), so calibration relies on the archive plus the team's judgement:

1. **Collect:** archived extracts for this FY (and last FY if available), the budget file, and whatever emails, trackers or notes the team still has.
2. **Shadow interviews:** sit with 2–3 analysts during one live cycle. Record *every* demand they look at and *why*.
3. **Replay:** run the archived extracts month by month through the rules engine. Check flag volumes (target: a workload the team accepts, e.g. 10–20% of demands) and whether any project would have been shown over budget.
4. **Label a sample:** in a workshop, the team reviews ~100 flags from 2 replayed cycles and marks each *would have questioned / wouldn't*. Also ask "which demands would you have questioned that aren't here?"
   - **Recall** target ≥ 90%, **precision** target ≥ 60% at first.
5. **Tune thresholds** from the labels, and turn any learned patterns back into explicit rules.
6. **Parallel run:** **3 cycles** in shadow mode next to the manual process. Review differences after each cycle.
7. **Go-live** with human approval on everything. Turn on auto-apply below threshold once agreement is stable.

---

## 11. Roadmap

| Phase | Scope | Indicative duration |
|---|---|---|
| **0. Discovery** | Shadowing, archive replay, labelling workshop, project register set-up (manager + class), budget file format agreed, rule catalogue v1 sign-off | 3–4 weeks |
| **1. MVP: deterministic core** | Ingestion, Demand/Spend routing, DQ, snapshots, rolling baseline, project budget position, history rules, dashboard with flagged demands, reasons and budget table, Excel export. Emails still sent manually | 6–8 weeks |
| **2. Workflow + GenAI** | Case management, triage queue, AI-drafted emails, reply form, LLM extraction, SLA/escalation, decision engine with budget guard, proposed deferral lists, approval queue | 6–8 weeks |
| **3. Autonomy & insight** | Auto-apply below threshold, source-update checks, GenAI narrative pack, Q&A, manager scorecards | 4–6 weeks |
| **4. ML** | Slippage prediction, threshold optimisation | After 12 months of data |

### Success KPIs

| KPI | Baseline (measure in Discovery) | Target |
|---|---|---|
| Analyst effort per cycle | ? hours | −70% |
| Cycle time (extract → published forecast) | ? days | ≤ 3 business days |
| Projects published over budget | ? | **0** (except spend-only overruns, which are flagged) |
| Clarification reply rate within SLA | ? | ≥ 85% |
| Manager slip rate (§6.6) | ? | −30% within 6 cycles |
| Demands with a documented reason for their status | ~0% | 100% |

---

## 12. Open Questions

> Answered so far: Q1–Q24 in the decisions log at the top. The remaining questions can be settled during Discovery (Phase 0).

### Data & source
1. Roughly how many **projects**, **demands** and **project managers** per extract?
2. Can the extract be **pulled automatically** (API, scheduled report) or must someone download it?
3. Are the budget file and extract in the **same currency and units**?

### Process
4. Are there **existing approval limits** to reuse for materiality?
5. Are any **projects or demands** always exempt, or always reviewed?
6. Is the **PMO** one shared contact, or one person per portfolio?
7. Does the final forecast get **loaded back into the third-party system**, or published as a report?
8. On which day is the extract taken, and when is the forecast due?

### Technology & governance
9. What is the client's **preferred stack** (Microsoft 365/Azure/Power Platform, AWS, GCP)? Are there **approved LLM providers**?
10. Can automated emails go **from a shared mailbox**? Is Teams preferred over email?
11. Are there **audit/SOX requirements** on forecast changes?
12. Who will **own the rule catalogue** after go-live (Finance Ops, FP&A, IT)?

---

## 13. Companion files

| File | Purpose |
|---|---|
| `Forecast_Rule_Catalogue.xlsx` | Every rule, threshold, decision and default from §6, for the client workshop. Parameters are editable, and rule conditions update from them |
| `Synthetic_Test_Data_FY27.xlsx` | Six fictional monthly extracts (Jul–Dec), baseline, budget file, project register and prior decisions, plus the **expected results** of the December run for every demand and project. Use it as the acceptance test for the rules engine |
| `synthetic_extracts/` | The same extracts, budget file and project register as separate files, to test file ingestion |

---

## 14. Assumptions in this draft

- Financial year runs Apr–Mar (any calendar is supported through configuration).
- One extract per month. Months close at month end, so the extract month is the first open month (M0).
- Each row is Demand or Spend and carries a Project ID (confirmed). Demand rows also carry a stable Demand ID (confirmed).
- A demand that turns into spend stays in the extract with value 0 (confirmed).
- Baseline = last month's published forecast for the current and later months (confirmed).
- Yearly budget per project from a finance file (confirmed). Consumption = Spend + remaining Demand (confirmed). The yearly budget must not be crossed; there is no monthly limit (confirmed).
- Spend rows cover all FY months, actuals plus committed (confirmed), and are summed for the budget check.
- The budget is fixed for the year: no transfers, no top-ups (confirmed). PMO is the escalation contact for all projects (confirmed).
- No category, PO or contract data.
- Owners update the third-party system after each decision (confirmed).
- One currency, or values already converted.
- Thresholds are illustrative and will be calibrated in Phase 0.
