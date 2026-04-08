"""Two-pass paper research — discover papers, then extract content.

Pass 1: paper_discover() — search across arxiv + Semantic Scholar, dedup, rank.
Pass 2: paper_extract() — fetch PDFs, extract sections, citations, code repos.

The agent provides judgment between passes (which papers to read deeply).
The tool provides mechanics (search APIs, PDF extraction, citation traversal).

Usage:
    from ptc_tools.recipes.paper import paper_discover, paper_extract
    import json

    # Pass 1: Discovery — agent gets paper overview
    disc = paper_discover(
        queries=["sim-to-real transfer manipulation", "domain randomization robotics"],
        categories=["cs.RO"],
    )
    print(json.dumps(disc, indent=2))
    # Agent reads abstracts, picks papers for deep analysis

    # Pass 2: Extraction — agent picks papers, gets full content
    top_ids = [p["arxiv_id"] for p in disc["papers"][:3] if p.get("arxiv_id")]
    deep = paper_extract(top_ids, citations=True, code=True)
    print(json.dumps(deep, indent=2))
"""

from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)


def paper_discover(
    queries: list[str],
    *,
    max_results: int = 10,
    categories: list[str] | None = None,
    year: str | None = None,
) -> dict:
    """Pass 1: Ranked papers with abstracts + citation counts.

    Runs each query through paper_search (arxiv + Semantic Scholar),
    merges and deduplicates by arxiv_id, ranks by citation count.
    Returns enough context for the agent to decide which papers
    deserve full extraction in Pass 2.

    Args:
        queries: Search queries to run (agent chooses these).
        max_results: Max results per query.
        categories: Arxiv category filters (e.g., ["cs.RO", "cs.CV"]).
        year: Year filter (e.g., "2024", "2023-2024").

    Returns:
        {
            "queries": list[str],
            "papers": [
                {
                    "arxiv_id": str | None,
                    "s2_id": str | None,
                    "title": str,
                    "abstract": str,
                    "citation_count": int,
                    "year": int | None,
                    "authors": list[str],
                    "query_count": int,  # how many queries returned this paper
                },
                ...  # sorted by citation_count desc
            ],
            "stats": {
                "queries_run": int,
                "total_hits": int,
                "unique_papers": int,
            },
            "errors": list[str],
        }
    """
    from ptc_tools.research.papers import paper_search

    start = time.monotonic()
    all_papers: dict[str, dict] = {}  # keyed by dedup_key
    errors: list[str] = []
    total_hits = 0

    for query in queries:
        try:
            result = paper_search(
                query,
                max_results=max_results,
                categories=categories,
                year=year,
            )
        except Exception as e:
            errors.append(f"Query {query!r}: {e}")
            continue

        papers = result.get("papers", result.get("results", []))
        total_hits += len(papers)

        for paper in papers:
            # Build dedup key: prefer arxiv_id, fall back to title
            arxiv_id = paper.get("arxiv_id") or paper.get("externalIds", {}).get("ArXiv")
            s2_id = paper.get("paperId") or paper.get("s2_id")
            title = paper.get("title", "")

            dedup_key = arxiv_id or s2_id or title.lower().strip()
            if not dedup_key:
                continue

            if dedup_key in all_papers:
                # Merge: increment query_count, keep higher citation count
                existing = all_papers[dedup_key]
                existing["query_count"] += 1
                new_cite = paper.get("citationCount", paper.get("citation_count", 0)) or 0
                if new_cite > (existing.get("citation_count") or 0):
                    existing["citation_count"] = new_cite
                # Fill in missing IDs
                if not existing.get("arxiv_id") and arxiv_id:
                    existing["arxiv_id"] = arxiv_id
                if not existing.get("s2_id") and s2_id:
                    existing["s2_id"] = s2_id
            else:
                # Extract authors list
                raw_authors = paper.get("authors", [])
                if raw_authors and isinstance(raw_authors[0], dict):
                    authors = [a.get("name", str(a)) for a in raw_authors]
                else:
                    authors = [str(a) for a in raw_authors]

                all_papers[dedup_key] = {
                    "arxiv_id": arxiv_id,
                    "s2_id": s2_id,
                    "title": title,
                    "abstract": paper.get("abstract", paper.get("summary", "")) or "",
                    "citation_count": paper.get("citationCount", paper.get("citation_count", 0)) or 0,
                    "year": paper.get("year"),
                    "authors": authors,
                    "query_count": 1,
                }

    # Sort by citation count descending
    papers_list = sorted(
        all_papers.values(),
        key=lambda p: (p.get("citation_count") or 0),
        reverse=True,
    )

    elapsed = (time.monotonic() - start) * 1000

    return {
        "queries": queries,
        "papers": papers_list,
        "stats": {
            "queries_run": len(queries),
            "total_hits": total_hits,
            "unique_papers": len(papers_list),
            "time_ms": round(elapsed, 1),
        },
        "errors": errors,
    }


def paper_extract(
    paper_ids: list[str],
    *,
    sections: list[str] | None = None,
    citations: bool = False,
    code: bool = False,
    max_pages: int = 30,
) -> dict:
    """Pass 2: Full text + sections + citation graph + code implementations.

    For each paper the agent chose from Pass 1 results, fetches the PDF,
    extracts text, optionally extracts specific sections, builds citation
    graphs, and finds code implementations.

    Args:
        paper_ids: List of arxiv IDs or S2 IDs to analyze.
        sections: Optional heading patterns to extract from paper text.
        citations: Fetch citation graph (papers citing/cited by this paper).
        code: Search for code implementations on GitHub.
        max_pages: Max PDF pages to extract per paper.

    Returns:
        {
            "papers": {
                id: {
                    "full_text": str | None,
                    "sections": {heading: str} | None,
                    "citations": dict | None,
                    "code_repos": list[dict] | None,
                    "error": str | None,
                },
                ...
            },
            "stats": {
                "papers_requested": int,
                "papers_fetched": int,
                "papers_failed": int,
                "time_ms": float,
            },
        }
    """
    from ptc_tools.research.paper_pipelines import (
        citation_graph,
        paper_fetch_pdf,
        paper_to_code,
    )

    start = time.monotonic()
    result_papers: dict[str, dict] = {}
    papers_fetched = 0
    papers_failed = 0

    for paper_id in paper_ids:
        paper_result: dict = {
            "full_text": None,
            "sections": None,
            "citations": None,
            "code_repos": None,
            "error": None,
        }

        # Fetch PDF and extract text
        try:
            pdf_result = paper_fetch_pdf(paper_id, pages=list(range(1, max_pages + 1)))
            if pdf_result.get("error"):
                paper_result["error"] = pdf_result["error"]
                papers_failed += 1
            else:
                full_text = pdf_result.get("markdown", pdf_result.get("text", ""))
                paper_result["full_text"] = full_text
                papers_fetched += 1

                # Section extraction if requested
                if sections and full_text:
                    from ptc_tools.research.pipelines import extract_sections

                    patterns = {s: s for s in sections}
                    extracted = extract_sections(full_text, patterns, max_chars=2000)
                    paper_result["sections"] = extracted.get("sections", {})

        except Exception as e:
            paper_result["error"] = f"PDF fetch: {e}"
            papers_failed += 1

        # Citation graph if requested
        if citations:
            try:
                cites = citation_graph(paper_id, depth=1)
                paper_result["citations"] = cites
            except Exception as e:
                if paper_result["error"]:
                    paper_result["error"] += f"; Citations: {e}"
                else:
                    paper_result["error"] = f"Citations: {e}"

        # Code implementations if requested
        if code:
            try:
                code_result = paper_to_code(arxiv_id=paper_id)
                paper_result["code_repos"] = code_result.get("repos", [])
            except Exception as e:
                if paper_result["error"]:
                    paper_result["error"] += f"; Code search: {e}"
                else:
                    paper_result["error"] = f"Code search: {e}"

        result_papers[paper_id] = paper_result

    elapsed = (time.monotonic() - start) * 1000

    return {
        "papers": result_papers,
        "stats": {
            "papers_requested": len(paper_ids),
            "papers_fetched": papers_fetched,
            "papers_failed": papers_failed,
            "time_ms": round(elapsed, 1),
        },
    }
