# PTC vs Traditional Agent Benchmark Report

> **Note**: Tasks 28-45 are scored on quality dimensions only. Token usage and
> wall-clock timing data were not captured for these tasks. The scorer assigns
> tie scores (0.5) for efficiency dimensions when both agents lack instrumentation.

Generated: 2026-03-10T16:10:50.891444

## Summary

| Metric | PTC Wins | Traditional Wins | Ties | Not Run |
|--------|----------|-----------------|------|---------|
| **Overall** | **32** | **13** | 0 | 0 |

## Per-Task Results

### Task 1: Single-File Config Inventory
**Winner: TRADITIONAL** (PTC: 0.720 vs Traditional: 0.730)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 5108 | 5681 |
| tool_calls | 3 | 3 |
| wall_clock | 50.23 | 31.22 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 2: Cross-Module Dataclass Census
**Winner: PTC** (PTC: 0.887 vs Traditional: 0.563)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 3067 | 69483 |
| tool_calls | 3 | 19 |
| wall_clock | 27.56 | 43.26 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 3: Import Dependency Graph
**Winner: TRADITIONAL** (PTC: 0.729 vs Traditional: 0.771)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 775 | 642 |
| tool_calls | 3 | 4 |
| wall_clock | 15.8 | 7.84 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.500 | 0.500 |

### Task 4: Threshold Parameter Audit
**Winner: TRADITIONAL** (PTC: 0.629 vs Traditional: 0.727)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 11210 | 5609 |
| tool_calls | 3 | 2 |
| wall_clock | 73.48 | 81.28 |
| accuracy | 0.892 | 0.892 |
| completeness | 0.867 | 0.867 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 5: Test Coverage Map
**Winner: PTC** (PTC: 0.837 vs Traditional: 0.663)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 1170 | 2047 |
| tool_calls | 3 | 21 |
| wall_clock | 19.6 | 37.76 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.500 | 0.500 |

### Task 6: Data Flow Trace
**Winner: PTC** (PTC: 0.422 vs Traditional: 0.286)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 4367 | 14764 |
| tool_calls | 4 | 5 |
| wall_clock | 28.12 | 22.39 |
| accuracy | 0.083 | 0.083 |
| completeness | 0.054 | 0.054 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 7: Codebase Statistics Dashboard
**Winner: PTC** (PTC: 0.915 vs Traditional: 0.585)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 1554 | 34948 |
| tool_calls | 4 | 27 |
| wall_clock | 39.98 | 68.75 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.500 | 0.500 |

### Task 8: Cold Start Overhead
**Winner: TRADITIONAL** (PTC: 0.698 vs Traditional: 0.752)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 92 | 78 |
| tool_calls | 3 | 2 |
| wall_clock | 5.71 | 4.27 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 9: Batch Read Efficiency
**Winner: TRADITIONAL** (PTC: 0.720 vs Traditional: 0.730)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 432 | 434 |
| tool_calls | 3 | 3 |
| wall_clock | 7.52 | 6.03 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 10: Iterative Refinement
**Winner: PTC** (PTC: 0.783 vs Traditional: 0.667)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 539 | 1593 |
| tool_calls | 3 | 4 |
| wall_clock | 14.2 | 9.04 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 11: Large Aggregation
**Winner: PTC** (PTC: 0.796 vs Traditional: 0.654)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 1375 | 1431 |
| tool_calls | 3 | 42 |
| wall_clock | 17.2 | 52.92 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 12: Small File Deep Analysis
**Winner: PTC** (PTC: 0.741 vs Traditional: 0.709)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 284 | 564 |
| tool_calls | 3 | 3 |
| wall_clock | 15.19 | 4.91 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 13: Large File Deep Analysis
**Winner: PTC** (PTC: 0.694 vs Traditional: 0.541)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 1266 | 2638 |
| tool_calls | 3 | 7 |
| wall_clock | 20.33 | 33.27 |
| accuracy | 0.750 | 0.750 |
| completeness | 0.700 | 0.700 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 14: Cross-Codebase Search
**Winner: TRADITIONAL** (PTC: 0.715 vs Traditional: 0.735)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 9901 | 8778 |
| tool_calls | 3 | 4 |
| wall_clock | 60.71 | 41.27 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 15: Multi-Config Comparison
**Winner: TRADITIONAL** (PTC: 0.638 vs Traditional: 0.812)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 3424 | 1654 |
| tool_calls | 10 | 2 |
| wall_clock | 80.9 | 53.52 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 16: Symbol Rename Audit
**Winner: TRADITIONAL** (PTC: 0.709 vs Traditional: 0.741)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 4125 | 3519 |
| tool_calls | 3 | 3 |
| wall_clock | 32.4 | 25.14 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 17: Test Stub Generation
**Winner: PTC** (PTC: 0.882 vs Traditional: 0.568)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 689 | 527528 |
| tool_calls | 3 | 11 |
| wall_clock | 15.94 | 18.5 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 18: Error Trace Localization
**Winner: TRADITIONAL** (PTC: 0.517 vs Traditional: 0.733)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 307340 | 3945 |
| tool_calls | 4 | 8 |
| wall_clock | 22.07 | 19.48 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 19: API Surface Extraction
**Winner: PTC** (PTC: 0.277 vs Traditional: 0.138)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 6543 | 7886 |
| tool_calls | 3 | 12 |
| wall_clock | 47.11 | 72.44 |
| accuracy | 0.000 | 0.000 |
| completeness | 0.000 | 0.000 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 20: Call Graph Analysis
**Winner: PTC** (PTC: 0.378 vs Traditional: 0.072)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 1292 | 19585 |
| tool_calls | 3 | 6 |
| wall_clock | 17.0 | 55.85 |
| accuracy | 0.000 | 0.000 |
| completeness | 0.000 | 0.000 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 21: Complexity Metrics
**Winner: PTC** (PTC: 0.768 vs Traditional: 0.582)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 1645 | 7305 |
| tool_calls | 3 | 3 |
| wall_clock | 18.63 | 33.16 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 0.500 | 0.500 |
| synthesis_depth | 0.000 | 0.000 |

### Task 22: Type Reference Analysis
**Winner: TRADITIONAL** (PTC: 0.691 vs Traditional: 0.710)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 1603 | 1670 |
| tool_calls | 3 | 3 |
| wall_clock | 19.51 | 11.98 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 0.750 | 0.750 |
| synthesis_depth | 0.000 | 0.000 |

### Task 23: Config Field Grouping
**Winner: PTC** (PTC: 0.779 vs Traditional: 0.671)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 2356 | 4781 |
| tool_calls | 3 | 3 |
| wall_clock | 29.27 | 47.13 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 24: Namespace Memory Stress
**Winner: PTC** (PTC: 0.530 vs Traditional: 0.398)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 3753 | 7317 |
| tool_calls | 3 | 7 |
| wall_clock | 40.63 | 50.68 |
| accuracy | 0.500 | 0.500 |
| completeness | 0.427 | 0.427 |
| structural_fidelity | 0.500 | 0.500 |
| synthesis_depth | 0.000 | 0.000 |

### Task 25: Large Output Stress
**Winner: TRADITIONAL** (PTC: 0.443 vs Traditional: 0.532)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 37484 | 75373 |
| tool_calls | 13 | 8 |
| wall_clock | 77.57 | 34.72 |
| accuracy | 0.571 | 0.571 |
| completeness | 0.502 | 0.502 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 26: Complex Single-Call
**Winner: PTC** (PTC: 0.692 vs Traditional: 0.327)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 292 | 11237 |
| tool_calls | 3 | 15 |
| wall_clock | 17.21 | 71.21 |
| accuracy | 0.489 | 0.489 |
| completeness | 0.416 | 0.416 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 27: Error Recovery
**Winner: PTC** (PTC: 0.727 vs Traditional: 0.723)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 2649 | 2397 |
| tool_calls | 5 | 7 |
| wall_clock | 41.69 | 41.92 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 28: Concurrent Module Analysis
**Winner: PTC** (PTC: 0.746 vs Traditional: 0.703)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 5 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 0.999 | 0.999 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 29: Inter-Agent File Coordination
**Winner: PTC** (PTC: 0.742 vs Traditional: 0.708)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 4 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 30: Sub-Agent Delegation
**Winner: PTC** (PTC: 0.746 vs Traditional: 0.704)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 5 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 31: Summary Report Generation
**Winner: PTC** (PTC: 0.746 vs Traditional: 0.704)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 5 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 32: Config Validation Script Generation
**Winner: PTC** (PTC: 0.746 vs Traditional: 0.704)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 5 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 33: Batch Config Transform
**Winner: PTC** (PTC: 0.758 vs Traditional: 0.692)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 10 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 34: HTTP API Interaction
**Winner: PTC** (PTC: 0.735 vs Traditional: 0.715)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 3 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 35: Multi-URL Fetch and Comparison
**Winner: PTC** (PTC: 0.746 vs Traditional: 0.660)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 5 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 0.900 |
| completeness | 1.000 | 0.877 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 36: DNS Resolution and Connectivity Check
**Winner: PTC** (PTC: 0.750 vs Traditional: 0.700)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 6 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 37: Pattern Grep
**Winner: PTC** (PTC: 0.635 vs Traditional: 0.615)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 3 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 38: Docstring Extraction
**Winner: PTC** (PTC: 0.628 vs Traditional: 0.223)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 4 |
| wall_clock | 0 | 0 |
| accuracy | 0.933 | 0.000 |
| completeness | 0.917 | 0.000 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.300 | 0.300 |

### Task 39: File Enumeration
**Winner: PTC** (PTC: 0.750 vs Traditional: 0.330)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 3 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 0.000 |
| completeness | 1.000 | 0.000 |
| structural_fidelity | 1.000 | 1.000 |
| synthesis_depth | 0.300 | 0.300 |

### Task 40: Config Trace
**Winner: PTC** (PTC: 0.642 vs Traditional: 0.453)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 4 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 0.600 |
| completeness | 1.000 | 0.532 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.000 | 0.300 |

### Task 41: Exit Paths
**Winner: PTC** (PTC: 0.642 vs Traditional: 0.623)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 4 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 1.000 |
| completeness | 1.000 | 1.000 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.000 | 0.300 |

### Task 42: Error Propagation
**Winner: PTC** (PTC: 0.642 vs Traditional: 0.381)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 4 |
| wall_clock | 0 | 0 |
| accuracy | 1.000 | 0.358 |
| completeness | 1.000 | 0.286 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.000 | 0.800 |

### Task 43: Type Flow
**Winner: PTC** (PTC: 0.640 vs Traditional: 0.608)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 4 |
| wall_clock | 0 | 0 |
| accuracy | 0.995 | 1.000 |
| completeness | 0.994 | 1.000 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.000 | 0.000 |

### Task 44: Validation Rules
**Winner: TRADITIONAL** (PTC: 0.632 vs Traditional: 0.673)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 4 |
| wall_clock | 0 | 0 |
| accuracy | 0.978 | 1.000 |
| completeness | 0.973 | 1.000 |
| structural_fidelity | 0.000 | 0.500 |
| synthesis_depth | 0.000 | 0.300 |

### Task 45: Test Completeness
**Winner: TRADITIONAL** (PTC: 0.521 vs Traditional: 0.635)

| Metric | PTC | Traditional |
|--------|-----|-------------|
| context_tokens | 0 | 0 |
| tool_calls | 2 | 4 |
| wall_clock | 0 | 0 |
| accuracy | 0.719 | 0.970 |
| completeness | 0.664 | 0.963 |
| structural_fidelity | 0.000 | 0.000 |
| synthesis_depth | 0.000 | 0.800 |

## Diagnostic Dimensions

| Dimension | PTC | Traditional |
|-----------|-----|-------------|
| Context buildup (total tokens) | 424,166 | 832,595 |
| Filter-before-return ratio | 0.113 | 0.045 |
| Total tool calls | 143 | 320 |
| Error/retry count | 0 | 0 |

**Token reduction: 49.1%** (PTC used 424,166 tokens vs Traditional 832,595)

## Hypothesis Evaluation

| # | Hypothesis | Tasks | Result |
|---|-----------|-------|--------|
| H1 | PTC token savings scale linearly with file count | 2, 5, 7 | CONFIRMED (3/3 tasks) |
| H2 | asyncio.gather provides wall-clock advantage | 5, 7 | CONFIRMED (2/2 tasks) |
| H3 | Filter-before-return is primary PTC value | 4, 7 | PARTIAL (1/2 tasks) |
| H4 | PTC has overhead on single-file tasks | 1 | CONFIRMED |
| H5 | Traditional hits context pressure earlier | 7 | CONFIRMED (1/1 tasks) |
| H6 | PTC accuracy >= traditional for aggregation | 2, 5, 7 | CONFIRMED (3/3 tasks) |
