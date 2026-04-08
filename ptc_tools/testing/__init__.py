"""In-container test benchmark system for ptc_tools.

Runs inside PTC containers where real dependencies (httpx, pymupdf4llm,
trafilatura, etc.) are available. Produces structured JSON results with
timing benchmarks.

Usage in ptc_execute:
    from ptc_tools.testing import run_suite
    print(run_suite())                      # fast + network tests
    print(run_suite(tags=["fast"]))         # fast only (no network)
    print(run_suite(tags=["slow"]))         # slow tests (PDF, multi-API)
    print(run_suite(modules=["papers"]))    # single module
    print(run_suite(save_baseline=True))    # save timing baseline

    from ptc_tools.testing import list_tests
    print(list_tests())                     # show all registered tests
"""

from ptc_tools.testing.runner import list_tests, run_module, run_suite
