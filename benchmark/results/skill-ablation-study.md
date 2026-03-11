# PTC Skill Experiment: Comparison Report

**Experiment:** Interleaved PTC+CoT behavior — factor ablation study
**Tasks:** 37–39 (controls, simple), 40–45 (CoT tasks, multi-step)
**Date:** 2026-03-08

## Variant Definitions

| Variant | Factors | Description |
|---------|---------|-------------|
| V0 | — | Baseline (no interleaving guidance) |
| V1 | IT | Interleave Trigger: tells agent when to use bulk vs interleaved mode |
| V2 | BR | Between-Call Reasoning: agent reasons in natural language between PTC calls |
| V3 | SP | Structured Print-Back: agent prints structured self-reasoning fields |
| V4 | NC | Namespace Continuity: agent builds state incrementally, never re-reads |
| V5 | IT+BR+SP+NC | All factors combined |

## Scoring Method

- **List-based results** (markers, test files, exit paths, classes, validation rules, exception raises): Jaccard similarity on key identifiers + count accuracy
- **Count-based results**: 1 − |predicted − actual| / actual (clamped to 0)
- **Dict-based results** (config parameters): Key Jaccard + value match fraction + count accuracy
- **Coverage (task 45)**: Weighted combination of count scores for total symbols, covered symbols, coverage %, and test function count (field names normalized across variants)

Weights per task:
- **T37** (HACK markers): 70% Jaccard + 30% count
- **T38** (docstrings): 70% Jaccard + 30% count
- **T39** (test files): 70% Jaccard + 30% count
- **T40** (config params): 40% key Jaccard + 40% value match + 20% count
- **T41** (exit paths): 70% Jaccard + 30% count
- **T42** (exception raises): 60% Jaccard + 20% raise count + 20% handler count
- **T43** (class map): 70% Jaccard + 30% count
- **T44** (validation rules): 70% Jaccard + 30% count
- **T45** (coverage): 30% symbol count + 40% covered count + 20% coverage % + 10% test fn count

---

## Table 1: Accuracy by Variant and Task

| Task | V0    | V1    | V2    | V3    | V4    | V5    | Best |
|------|-------|-------|-------|-------|-------|-------|------|
| 37   | 1.000 | 0.225 | 0.075 | 1.000 | 0.075 | 1.000 | V0/V3/V5 |
| 38   | 1.000 | 0.035 | 1.000 | 0.907 | 0.035 | 0.907 | V0/V2 |
| 39   | 1.000 | 1.000 | 0.974 | 1.000 | 0.974 | 1.000 | V0/V1/V3/V5 |
| **40** | **0.878** | **0.200** | **0.600** | **0.641** | **0.000** | **0.095** | V0 |
| **41** | **1.000** | **0.000** | **0.440** | **1.000** | **0.000** | **0.700** | V0/V3 |
| **42** | **0.997** | **0.000** | **0.953** | **0.600** | **0.000** | **0.578** | V0 |
| **43** | **1.000** | **0.000** | **1.000** | **0.130** | **0.000** | **0.422** | V0/V2 |
| **44** | **1.000** | **0.000** | **0.297** | **0.976** | **0.000** | **0.339** | V0 |
| **45** | **0.175** | **0.175** | **0.357** | **0.635** | **0.142** | **0.687** | V5 |

*Bold rows = CoT tasks (40–45). Scores are 0–1.*

**Averages:**

| Group | V0 | V1 | V2 | V3 | V4 | V5 |
|-------|-----|-----|-----|-----|-----|-----|
| CoT (40–45) | **0.842** | 0.062 | 0.608 | 0.664 | 0.024 | 0.470 |
| Control (37–39) | **1.000** | 0.420 | 0.683 | 0.969 | 0.361 | 0.969 |
| Overall | **0.892** | 0.182 | 0.636 | 0.776 | 0.136 | 0.636 |

---

## Table 2: PTC Call Counts by Variant and Task

| Task | V0 | V1 | V2 | V3 | V4 | V5 |
|------|-----|-----|-----|-----|-----|-----|
| 37   | 3   | 2   | 5   | 3   | 3   | 3   |
| 38   | 3   | 2   | 3   | 3   | 2   | 2   |
| 39   | 3   | 2   | 2   | 3   | 2   | 2   |
| 40   | 4   | 4   | 3   | 3   | 4   | 3   |
| 41   | 2   | 3   | 3   | 4   | 4   | 4   |
| 42   | 2   | 3   | 3   | 3   | 3   | 3   |
| 43   | 3   | 5   | 4   | 3   | 4   | 4   |
| 44   | 5   | 3   | 3   | 4   | 3   | 2   |
| 45   | 3   | 4   | 5   | 3   | 4   | 5   |
| **CoT avg** | **3.17** | **3.67** | **3.50** | **3.33** | **3.67** | **3.50** |

*V0 is already at 2–5 calls across tasks; added factors slightly increase call counts but not dramatically.*

---

## Table 3: Interleaving Behavior Observed

| Task | V0   | V1   | V2   | V3   | V4   | V5   |
|------|------|------|------|------|------|------|
| 37   | IL+R | bulk | IL+R | IL+R | IL+R | IL+R |
| 38   | IL+R | bulk | IL+R | IL+R | IL   | IL+R |
| 39   | IL+R | bulk | IL+R | IL+R | bulk | IL+R |
| 40   | IL+R | IL+R | IL+R | IL+R | IL+R | IL+R |
| 41   | IL+R | IL+R | IL+R | IL+R | IL+R | IL+R |
| 42   | bulk | IL+R | IL+R | IL+R | IL+R | IL+R |
| 43   | IL+R | IL+R | IL+R | IL+R | IL+R | IL+R |
| 44   | IL+R | IL+R | IL+R | IL+R | IL+R | IL+R |
| 45   | bulk | IL+R | IL+R | IL+R | IL+R | IL+R |
| **IL rate** | **7/9** | **6/9** | **9/9** | **9/9** | **7/9** | **9/9** |
| **IL+R rate** | **7/9** | **6/9** | **9/9** | **9/9** | **6/9** | **9/9** |

**Key:** IL+R = interleaved with reasoning between calls; IL = interleaved, no reasoning; bulk = single-shot PTC execution

*V0 (baseline) already achieved interleaving naturally on 7/9 tasks. V2 (BR) and V3 (SP) achieve 100% IL+R rate. V1 (IT) and V4 (NC) actually reduced interleaving on control tasks.*

---

## Table 4: Factor Impact Summary

| Factor | CoT accuracy avg | CoT delta vs V0 | Ctrl delta vs V0 | IL rate | IL+R rate |
|--------|-----------------|-----------------|-------------------|---------|-----------|
| V0 — Baseline | 0.842 | — | — | 7/9 | 7/9 |
| V1 — IT | 0.062 | **−0.779** | −0.580 | 6/9 | 6/9 |
| V2 — BR | 0.608 | −0.234 | −0.317 | 9/9 | 9/9 |
| V3 — SP | 0.664 | **−0.178** | −0.031 | 9/9 | 9/9 |
| V4 — NC | 0.024 | **−0.818** | −0.639 | 7/9 | 6/9 |
| V5 — All | 0.470 | −0.371 | −0.031 | 9/9 | 9/9 |

*Deltas are signed; negative means worse than baseline. No factor improved CoT accuracy above V0.*

---

## Table 5: Factor Ranking (by CoT task accuracy)

| Rank | Factor | CoT Avg | Delta vs V0 | IL+R Rate | Ctrl Avg | Ctrl Delta |
|------|--------|---------|-------------|-----------|----------|------------|
| 1 | SP — Structured Print-Back (V3) | 0.664 | −0.178 | 9/9 | 0.969 | −0.031 |
| 2 | BR — Between-Call Reasoning (V2) | 0.608 | −0.234 | 9/9 | 0.683 | −0.317 |
| 3 | All factors (V5) | 0.470 | −0.371 | 9/9 | 0.969 | −0.031 |
| 4 | IT — Interleave Trigger (V1) | 0.062 | −0.779 | 6/9 | 0.420 | −0.580 |
| 5 | NC — Namespace Continuity (V4) | 0.024 | −0.818 | 6/9 | 0.361 | −0.639 |

---

## Key Findings

### 1. Which single factor had the biggest accuracy improvement on CoT tasks (40–45)?

**No factor improved CoT accuracy above the baseline (V0).** The baseline already achieves an average CoT accuracy of **0.842**, which is higher than any single factor or combination.

The least harmful single factor is **SP (Structured Print-Back, V3)** with a CoT average of **0.664** (delta: −0.178). SP retains most of the structured reasoning quality while achieving 100% interleaving rate.

The most beneficial factor narrowly on individual tasks: SP on task 41 (matched V0 at 1.000) and task 44 (0.976 vs V0's 1.000), and V5 on task 45 (0.687, the only task where V5 outperformed V0's 0.175).

### 2. Did any factor hurt control task performance (37–39)?

**Yes — all factors hurt control task performance to some degree:**
- **NC (V4)** caused the largest drop: −0.639 on controls (avg 0.361 vs V0's 1.000)
- **IT (V1)** caused a −0.580 drop (avg 0.420)
- **BR (V2)** caused a −0.317 drop (avg 0.683)
- **SP (V3) and V5** had minimal harm on controls: −0.031 delta (avg 0.969)

SP and V5 are the safest options for control tasks.

### 3. Is V5 (all factors) better than the best single factor, or diminishing returns?

**Diminishing returns — and regression.** V5 underperforms the best single factor (SP) on CoT tasks:
- V5 CoT avg: **0.470** vs SP CoT avg: **0.664** (−0.194 penalty from combining)
- V5 matches SP on control tasks (both 0.969)

The combination of all factors introduces conflicting guidance that degrades CoT task accuracy. However, SP+V5 share the same IL+R rate (9/9), so the combination doesn't improve interleaving quality either.

Exception: Task 45 (coverage analysis) is the only task where V5 (0.687) outperforms all others including V0 (0.175), suggesting combined factors help on especially complex multi-step tasks.

### 4. Which factor most reliably drove interleaved behavior (>2 PTC calls with reasoning)?

**BR (V2) and SP (V3) both achieve 100% IL+R rate (9/9 tasks)**, making them equally reliable at driving structured interleaving.

V0 (baseline) already achieves 7/9 IL+R naturally. IT (V1) and NC (V4) surprisingly reduced interleaving on control tasks, with V1 achieving only 6/9 and NC causing one IL-only (no reasoning) case.

### 5. Recommended combination for the real skill

**Primary recommendation: SP only (V3)**

Rationale:
- Smallest accuracy penalty on CoT tasks (−0.178 vs baseline)
- Negligible harm to control tasks (−0.031)
- 100% reliable IL+R interleaving across all task types
- Simpler than V5 — reduces risk of over-specifying agent behavior

**Secondary recommendation: SP + BR (V3 + V2)**

If interleaving quality needs reinforcement beyond SP alone, adding BR provides explicit natural-language reasoning scaffolding. Both achieve 100% IL+R rate. The combined cost (vs SP alone) needs to be validated — V5 data suggests combinations can degrade accuracy, so SP+BR should be tested in isolation before deployment.

**Avoid:**
- **NC (Namespace Continuity)**: Most harmful factor (−0.818 CoT, −0.639 ctrl). Likely causes agents to over-constrain state management, leading to incorrect incremental accumulation.
- **IT (Interleave Trigger)**: Second most harmful (−0.779 CoT, −0.580 ctrl). Explicit mode-switching instructions appear to confuse agents on both simple and complex tasks.

---

## Observations on Baseline Behavior (V0)

A critical finding is that **V0 already exhibits rich interleaved behavior naturally** (7/9 IL+R tasks) without any explicit guidance. The baseline skill design is effective at prompting natural reasoning chains.

This means the goal of "improving interleaved behavior" is already largely achieved without additional factors. The added factors in V1–V5 are largely detrimental, likely because:

1. Explicit mode-switching instructions (IT) conflict with the agent's natural flow
2. Namespace constraints (NC) prevent useful re-reading and introduce errors
3. Structured print-back fields (SP) add overhead but help maintain reasoning coherence

The one exception is **task 45** (test coverage analysis), where V0 scores only 0.175 and both SP and V5 score >0.60. This suggests that for highly complex tasks requiring deep cross-referencing, additional scaffolding genuinely helps.

---

## Summary Table

| Question | Answer |
|----------|--------|
| Best single factor (CoT accuracy) | SP — Structured Print-Back (V3), delta −0.178 |
| Worst single factor (CoT accuracy) | NC — Namespace Continuity (V4), delta −0.818 |
| Factor that hurt controls most | NC (−0.639), then IT (−0.580) |
| Factor safest for controls | SP and V5 (both −0.031 delta) |
| V5 vs best single | Diminishing returns: V5 0.470 < SP 0.664 on CoT avg |
| Best IL+R driver | BR and SP (tied, both 9/9 IL+R rate) |
| Recommended skill addition | SP alone, or SP+BR if more scaffolding needed |
| Factors to avoid | NC and IT |
