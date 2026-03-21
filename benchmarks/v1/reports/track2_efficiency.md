# PTC vs Traditional Agent Benchmark Report

Generated: 2026-03-05T21:50:06.822996

## Summary

| Metric | PTC Wins | Traditional Wins | Ties |
|--------|----------|-----------------|------|
| **Overall** | **6** | **5** | 0 |

## Per-Task Results

### Task 1: Single-File Config Inventory
**Winner: TRADITIONAL** (PTC: 0.633 vs Traditional: 0.817)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 8129 | 5681 |
| tool_calls | 19 | 3 |
| wall_clock | 127.29 | 25.99 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 2: Cross-Module Dataclass Census
**Winner: PTC** (PTC: 0.863 vs Traditional: 0.587)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 3797 | 34253 |
| tool_calls | 4 | 19 |
| wall_clock | 35.84 | 44.49 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 3: Import Dependency Graph
**Winner: TRADITIONAL** (PTC: 0.749 vs Traditional: 0.751)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 544 | 642 |
| tool_calls | 3 | 4 |
| wall_clock | 19.94 | 9.25 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.500 | 0.500 |

### Task 4: Threshold Parameter Audit
**Winner: TRADITIONAL** (PTC: 0.676 vs Traditional: 0.701)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 7662 | 7183 |
| tool_calls | 3 | 4 |
| wall_clock | 79.46 | 63.71 |
| accuracy | 0.892 | 0.940 |
| completeness | 0.867 | 0.925 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 5: Test Coverage Map
**Winner: PTC** (PTC: 0.672 vs Traditional: 0.662)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 2261 | 2078 |
| tool_calls | 9 | 18 |
| wall_clock | 99.04 | 37.59 |
| accuracy | 0.846 | 0.769 |
| completeness | 0.812 | 0.722 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.500 | 0.500 |

### Task 6: Data Flow Trace
**Winner: PTC** (PTC: 0.569 vs Traditional: 0.393)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 4005 | 13789 |
| tool_calls | 6 | 17 |
| wall_clock | 49.04 | 40.59 |
| accuracy | 0.417 | 0.417 |
| completeness | 0.343 | 0.343 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 7: Codebase Statistics Dashboard
**Winner: PTC** (PTC: 0.852 vs Traditional: 0.618)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 1980 | 16801 |
| tool_calls | 7 | 13 |
| wall_clock | 82.19 | 51.67 |
| accuracy | 1.000 | 0.931 |
| completeness | 1.000 | 0.915 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.500 | 0.500 |

### Task 8: Cold Start Overhead
**Winner: PTC** (PTC: 0.735 vs Traditional: 0.714)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 89 | 120 |
| tool_calls | 3 | 3 |
| wall_clock | 9.46 | 7.14 |
| accuracy | 0.997 | 1.000 |
| completeness | 0.996 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 9: Batch Read Efficiency
**Winner: PTC** (PTC: 0.776 vs Traditional: 0.674)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 311 | 644 |
| tool_calls | 3 | 4 |
| wall_clock | 11.31 | 11.63 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 10: Iterative Refinement
**Winner: TRADITIONAL** (PTC: 0.722 vs Traditional: 0.728)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 1189 | 1975 |
| tool_calls | 5 | 4 |
| wall_clock | 40.09 | 11.32 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 11: Large Aggregation
**Winner: TRADITIONAL** (PTC: 0.722 vs Traditional: 0.728)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 2717 | 2480 |
| tool_calls | 5 | 6 |
| wall_clock | 49.28 | 46.39 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

## Diagnostic Dimensions

| Dimension | PTC | Traditional |
|-----------|-----|-------------|
| Context buildup (total tokens) | 36,351 | 89,308 |
| Filter-before-return ratio | 0.773 | 0.182 |
| Total tool calls | 69 | 97 |
| Error/retry count | 0 | 0 |

**Token reduction: 59.3%** (PTC used 36,351 tokens vs Traditional 89,308)

## Hypothesis Evaluation

| # | Hypothesis | Tasks | Result |
|---|-----------|-------|--------|
| H1 | PTC token savings scale linearly with file count | 2, 5, 7 | PARTIAL (2/3 tasks) |
| H2 | asyncio.gather provides wall-clock advantage | 5, 7 | REJECTED (0/2 tasks) |
| H3 | Filter-before-return is primary PTC value | 4, 7 | PARTIAL (1/2 tasks) |
| H4 | PTC has overhead on single-file tasks | 1 | CONFIRMED |
| H5 | Traditional hits context pressure earlier | 7 | CONFIRMED (1/1 tasks) |
| H6 | PTC accuracy >= traditional for aggregation | 2, 5, 7 | CONFIRMED (3/3 tasks) |
