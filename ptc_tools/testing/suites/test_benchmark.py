"""Benchmark tests for two-pass research pipeline.

Pass 1 (discover): search speed, result count, dedup effectiveness.
Pass 2 (extract): fetch success rate, section/entity extraction quality.
Integration: full two-pass flow meets quality thresholds.

All tests tagged "benchmark" (requires network).
"""

import time

from ptc_tools.testing.runner import test


@test(tags=["benchmark"])
def test_discover_quality():
    """Discovery pass returns sufficient unique results with snippets.

    Thresholds:
      - Unique URLs: >= 5
      - Snippets present: >= 80% of results
      - Wall time: < 10s
    """
    from ptc_tools.research.recipes import research_discover

    start = time.monotonic()
    result = research_discover(
        queries=[
            "Python async web frameworks FastAPI Starlette 2026",
            "ASGI framework performance benchmarks comparison",
            "FastAPI vs Django vs Flask async support",
        ],
    )
    elapsed = time.monotonic() - start

    results = result["results"]
    with_snippets = [r for r in results if r.get("snippet")]

    errors = []
    if len(results) < 5:
        errors.append(f"Unique URLs: {len(results)} < 5")
    if results and len(with_snippets) / len(results) < 0.8:
        pct = len(with_snippets) / len(results) * 100
        errors.append(f"Snippets present: {pct:.0f}% < 80%")
    if elapsed > 10:
        errors.append(f"Wall time: {elapsed:.1f}s > 10s")

    assert not errors, (
        f"Discovery quality not met:\n"
        + "\n".join(f"  - {e}" for e in errors)
        + f"\n\nStats: {len(results)} results, {len(with_snippets)} with snippets, {elapsed:.1f}s"
    )


@test(tags=["benchmark"])
def test_extract_quality():
    """Extraction pass fetches and extracts from real sources.

    Thresholds:
      - Sources fetched: >= 2
      - Section extraction: >= 1 non-empty section
      - Entity found: >= 1 entity with source_count > 0
      - Wall time: < 20s
    """
    from ptc_tools.research.recipes import research_extract

    start = time.monotonic()
    result = research_extract(
        sources={
            "pydantic": "https://docs.pydantic.dev/latest/",
            "fastapi": "https://fastapi.tiangolo.com/",
        },
        sections=["Performance", "Features"],
        entities=["Pydantic", "FastAPI", "Starlette"],
    )
    elapsed = time.monotonic() - start

    fetched = result["stats"].get("fetched", 0)
    non_empty_sections = sum(
        1 for source_secs in result["sections"].values()
        for sec_text in source_secs.values()
        if sec_text
    )
    entities_found = sum(
        1 for e in result["entities"].values()
        if e.get("source_count", 0) > 0
    )

    errors = []
    if fetched < 2:
        errors.append(f"Sources fetched: {fetched} < 2")
    if non_empty_sections < 1:
        errors.append(f"Non-empty sections: {non_empty_sections} < 1")
    if entities_found < 1:
        errors.append(f"Entities found: {entities_found} < 1")
    if elapsed > 20:
        errors.append(f"Wall time: {elapsed:.1f}s > 20s")

    assert not errors, (
        f"Extraction quality not met:\n"
        + "\n".join(f"  - {e}" for e in errors)
        + f"\n\nStats: {fetched} fetched, {non_empty_sections} sections, "
        + f"{entities_found} entities, {elapsed:.1f}s"
    )


@test(tags=["benchmark"])
def test_two_pass_integration_quality():
    """Full two-pass flow meets end-to-end quality thresholds.

    Thresholds:
      - Discovery returns >= 5 results
      - Extraction fetches >= 2 sources
      - At least 1 entity found across sources
      - Total wall time: < 25s
    """
    from ptc_tools.research.recipes import research_discover, research_extract

    start = time.monotonic()

    # Pass 1
    disc = research_discover(queries=[
        "mypy vs pyright Python type checker speed accuracy",
        "Python type checking tools comparison 2026",
    ])

    # Pass 2: pick top 3 sources
    top_sources = {}
    for r in disc["results"][:3]:
        name = r.get("title", r["url"])[:50]
        if name in top_sources:
            name = f"{name}_{len(top_sources)}"
        top_sources[name] = r["url"]

    deep = research_extract(
        sources=top_sources,
        entities=["mypy", "pyright"],
    )

    elapsed = time.monotonic() - start

    errors = []
    if len(disc["results"]) < 5:
        errors.append(f"Discovery results: {len(disc['results'])} < 5")
    if deep["stats"].get("fetched", 0) < 2:
        errors.append(f"Extraction fetched: {deep['stats'].get('fetched', 0)} < 2")
    entities_found = sum(
        1 for e in deep["entities"].values() if e.get("source_count", 0) > 0
    )
    if entities_found < 1:
        errors.append(f"Entities found: {entities_found} < 1")
    if elapsed > 25:
        errors.append(f"Wall time: {elapsed:.1f}s > 25s")

    assert not errors, (
        f"Two-pass integration quality not met:\n"
        + "\n".join(f"  - {e}" for e in errors)
        + f"\n\nStats: {len(disc['results'])} discovered, "
        + f"{deep['stats'].get('fetched', 0)} fetched, "
        + f"{entities_found} entities, {elapsed:.1f}s"
    )
