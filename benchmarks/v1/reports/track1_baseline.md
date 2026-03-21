# PTC vs Traditional Agent Benchmark Report

Generated: 2026-03-05T21:29:15.637105

## Summary

| Metric | PTC Wins | Traditional Wins | Ties |
|--------|----------|-----------------|------|
| **Overall** | **4** | **3** | 0 |

## Per-Task Results

### Task 1: Single-File Config Inventory
**Winner: TRADITIONAL** (PTC: 0.674 vs Traditional: 0.776)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 5466 | 5681 |
| tool_calls | 14 | 3 |
| wall_clock | 80.56 | 33.37 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 2: Cross-Module Dataclass Census
**Winner: PTC** (PTC: 0.895 vs Traditional: 0.555)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 3075 | 31518 |
| tool_calls | 3 | 19 |
| wall_clock | 30.83 | 128.63 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 3: Import Dependency Graph
**Winner: TRADITIONAL** (PTC: 0.721 vs Traditional: 0.779)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 831 | 642 |
| tool_calls | 3 | 4 |
| wall_clock | 24.47 | 10.25 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.500 | 0.500 |

### Task 4: Threshold Parameter Audit
**Winner: TRADITIONAL** (PTC: 0.624 vs Traditional: 0.732)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 11246 | 5224 |
| tool_calls | 3 | 2 |
| wall_clock | 75.45 | 82.53 |
| accuracy | 0.892 | 0.892 |
| completeness | 0.867 | 0.867 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 5: Test Coverage Map
**Winner: PTC** (PTC: 0.825 vs Traditional: 0.508)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 2098 | 13693 |
| tool_calls | 5 | 39 |
| wall_clock | 40.09 | 64.82 |
| accuracy | 0.846 | 0.769 |
| completeness | 0.812 | 0.722 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.500 | 0.500 |

### Task 6: Data Flow Trace
**Winner: PTC** (PTC: 0.601 vs Traditional: 0.394)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 5191 | 12608 |
| tool_calls | 4 | 16 |
| wall_clock | 39.26 | 48.04 |
| accuracy | 0.500 | 0.417 |
| completeness | 0.427 | 0.343 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 7: Codebase Statistics Dashboard
**Winner: PTC** (PTC: 0.904 vs Traditional: 0.558)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 2635 | 21108 |
| tool_calls | 4 | 35 |
| wall_clock | 53.99 | 111.41 |
| accuracy | 1.000 | 0.914 |
| completeness | 1.000 | 0.894 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.500 | 0.500 |

## Diagnostic Dimensions

| Dimension | PTC | Traditional |
|-----------|-----|-------------|
| Context buildup (total tokens) | 33,132 | 93,055 |
| Filter-before-return ratio | 0.601 | 0.166 |
| Total tool calls | 38 | 120 |
| Error/retry count | 0 | 0 |

**Token reduction: 64.4%** (PTC used 33,132 tokens vs Traditional 93,055)

## Hypothesis Evaluation

| # | Hypothesis | Tasks | Result |
|---|-----------|-------|--------|
| H1 | PTC token savings scale linearly with file count | 2, 5, 7 | CONFIRMED (3/3 tasks) |
| H2 | asyncio.gather provides wall-clock advantage | 5, 7 | CONFIRMED (2/2 tasks) |
| H3 | Filter-before-return is primary PTC value | 4, 7 | PARTIAL (1/2 tasks) |
| H4 | PTC has overhead on single-file tasks | 1 | CONFIRMED |
| H5 | Traditional hits context pressure earlier | 7 | CONFIRMED (1/1 tasks) |
| H6 | PTC accuracy >= traditional for aggregation | 2, 5, 7 | CONFIRMED (3/3 tasks) |
