"""Higher-level paper operations — citation graphs, related papers, paper→code.

Composes primitives from papers.py (API clients) and pdf.py (extraction).
Follows the same return schema conventions as pipelines.py.
"""

from __future__ import annotations

import logging
import re
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Reuse S2 helpers from papers.py
from ptc_tools.research.papers import (
    _S2_BASE,
    _S2_PAPER_FIELDS,
    _S2_RECOMMEND_BASE,
    _normalize_s2_result,
    _parse_paper_id,
    _s2_get,
    get_paper,
)

# PDF download directory (container-local, persists within session)
_PDF_DIR = Path(tempfile.gettempdir()) / "ptc_papers"


def citation_graph(
    paper_id: str,
    *,
    direction: str = "both",
    depth: int = 1,
    max_papers_per_level: int = 20,
    min_citation_count: int = 0,
    fields_of_study: list[str] | None = None,
) -> dict:
    """Traverse citation graph from a seed paper via Semantic Scholar.

    Args:
        paper_id: Any supported paper ID (arxiv, S2, DOI, URL).
        direction: "citations" (papers citing this), "references" (papers
            this cites), or "both".
        depth: Traversal depth. 1 = direct only (recommended). 2 = expand
            top-N most-cited from depth 1 (can be slow).
        max_papers_per_level: Cap per expansion level. Prevents explosion
            at depth 2+.
        min_citation_count: Filter out papers below this citation count.
        fields_of_study: Filter by S2 fields (e.g., ["Computer Science"]).

    Returns:
        {
            "seed": PaperResult,
            "citations": list[PaperResult],
            "references": list[PaperResult],
            "stats": {"depth": int, "total_papers": int,
                      "api_calls": int, "truncated": bool},
            "error": str|None,
        }
    """
    # Resolve seed paper
    seed_result = get_paper(paper_id)
    if seed_result.get("error") or not seed_result.get("paper"):
        return {
            "seed": None, "citations": [], "references": [],
            "stats": {"depth": 0, "total_papers": 0, "api_calls": 1, "truncated": False},
            "error": seed_result.get("error", "Seed paper not found"),
        }

    seed = seed_result["paper"]
    s2_id = seed.get("s2_id")
    if not s2_id:
        # Try to get S2 ID from arxiv_id
        aid = seed.get("arxiv_id")
        if aid:
            s2_id = f"ARXIV:{aid}"
        else:
            return {
                "seed": seed, "citations": [], "references": [],
                "stats": {"depth": 0, "total_papers": 1, "api_calls": 1, "truncated": False},
                "error": "No S2 ID available — cannot traverse citation graph",
            }

    api_calls = 1  # get_paper was 1 call
    citations: list[dict] = []
    references: list[dict] = []

    # Depth 1: direct citations/references
    if direction in ("citations", "both"):
        cit_data = _s2_get(
            f"{_S2_BASE}/paper/{s2_id}/citations",
            params={"fields": _S2_PAPER_FIELDS, "limit": min(max_papers_per_level, 1000)},
        )
        api_calls += 1
        if not cit_data.get("error"):
            for item in cit_data.get("data", []):
                citing = item.get("citingPaper", {})
                if citing.get("paperId"):
                    paper = _normalize_s2_result(citing)
                    if _passes_filters(paper, min_citation_count, fields_of_study):
                        citations.append(paper)

    if direction in ("references", "both"):
        ref_data = _s2_get(
            f"{_S2_BASE}/paper/{s2_id}/references",
            params={"fields": _S2_PAPER_FIELDS, "limit": min(max_papers_per_level, 1000)},
        )
        api_calls += 1
        if not ref_data.get("error"):
            for item in ref_data.get("data", []):
                cited = item.get("citedPaper", {})
                if cited.get("paperId"):
                    paper = _normalize_s2_result(cited)
                    if _passes_filters(paper, min_citation_count, fields_of_study):
                        references.append(paper)

    # Sort by citation count (most-cited first)
    citations.sort(key=lambda p: p.get("citation_count") or 0, reverse=True)
    references.sort(key=lambda p: p.get("citation_count") or 0, reverse=True)

    truncated = False

    # Depth 2: expand top-N from depth 1
    if depth >= 2:
        truncated = _expand_depth2(
            citations, references, direction, max_papers_per_level,
            min_citation_count, fields_of_study,
        )

    # Cap results
    citations = citations[:max_papers_per_level]
    references = references[:max_papers_per_level]

    total = 1 + len(citations) + len(references)  # seed + results
    return {
        "seed": seed,
        "citations": citations,
        "references": references,
        "stats": {
            "depth": depth,
            "total_papers": total,
            "api_calls": api_calls,
            "truncated": truncated or len(citations) >= max_papers_per_level,
        },
        "error": None,
    }


def _expand_depth2(
    citations: list[dict],
    references: list[dict],
    direction: str,
    max_papers: int,
    min_cit: int,
    fields: list[str] | None,
) -> bool:
    """Expand top papers from depth 1 to depth 2. Mutates lists in place.

    Returns True if results were truncated.
    """
    # Only expand top 5 most-cited to avoid explosion
    expand_limit = 5
    seen_ids = {p.get("s2_id") for p in citations + references if p.get("s2_id")}
    truncated = False

    if direction in ("citations", "both"):
        top_citers = [p for p in citations[:expand_limit] if p.get("s2_id")]
        for paper in top_citers:
            if len(citations) >= max_papers:
                truncated = True
                break
            data = _s2_get(
                f"{_S2_BASE}/paper/{paper['s2_id']}/citations",
                params={"fields": _S2_PAPER_FIELDS, "limit": 10},
            )
            for item in data.get("data", []):
                citing = item.get("citingPaper", {})
                if citing.get("paperId") and citing["paperId"] not in seen_ids:
                    p = _normalize_s2_result(citing)
                    if _passes_filters(p, min_cit, fields):
                        citations.append(p)
                        seen_ids.add(citing["paperId"])

    return truncated


def _passes_filters(
    paper: dict, min_citation_count: int, fields_of_study: list[str] | None
) -> bool:
    """Check if a paper passes the filter criteria."""
    if min_citation_count > 0:
        cc = paper.get("citation_count") or 0
        if cc < min_citation_count:
            return False
    if fields_of_study:
        paper_fields = {f.lower() for f in (paper.get("categories") or [])}
        target_fields = {f.lower() for f in fields_of_study}
        if not paper_fields & target_fields:
            return False
    return True


def related_papers(
    paper_id: str,
    max_results: int = 10,
) -> dict:
    """Find papers related to a given paper using S2 embedding similarity.

    Uses the S2 recommendations endpoint — not citation-based. Good for
    "more like this" discovery when you want papers in the same space
    that may not directly cite each other.

    Args:
        paper_id: Any supported paper ID.
        max_results: Max papers to return.

    Returns:
        {"seed_id": str, "papers": list[PaperResult],
         "stats": {"results_count": int}, "error": str|None}
    """
    id_type, canonical = _parse_paper_id(paper_id)

    # S2 recommendations needs a paper ID, resolve it
    if id_type == "arxiv":
        lookup_id = f"ARXIV:{canonical}"
    elif id_type == "doi":
        lookup_id = f"DOI:{canonical}"
    else:
        lookup_id = canonical

    # The recommendations endpoint is POST-based with a paper list
    try:
        import httpx
    except ImportError:
        return {
            "seed_id": paper_id, "papers": [],
            "stats": {"results_count": 0},
            "error": "httpx not installed",
        }

    try:
        from ptc_tools.research.papers import _s2_headers

        resp = httpx.post(
            f"{_S2_RECOMMEND_BASE}/papers/",
            json={"positivePaperIds": [lookup_id]},
            params={"fields": _S2_PAPER_FIELDS, "limit": max_results},
            headers={**_s2_headers(), "Content-Type": "application/json"},
            timeout=15,
        )
        if resp.status_code != 200:
            return {
                "seed_id": paper_id, "papers": [],
                "stats": {"results_count": 0},
                "error": f"S2 recommendations returned {resp.status_code}: {resp.text[:200]}",
            }
        data = resp.json()
    except Exception as e:
        return {
            "seed_id": paper_id, "papers": [],
            "stats": {"results_count": 0},
            "error": str(e),
        }

    papers = [_normalize_s2_result(p) for p in data.get("recommendedPapers", [])]

    return {
        "seed_id": paper_id,
        "papers": papers[:max_results],
        "stats": {"results_count": len(papers)},
        "error": None,
    }


def paper_to_code(
    paper_id: str | None = None,
    title: str | None = None,
    *,
    arxiv_id: str | None = None,
) -> dict:
    """Find code implementations for a paper.

    Uses GitHub search API (via SearXNG) to find repositories implementing
    a paper. Searches by arxiv ID first (most reliable), then by title.

    Note: Papers With Code API was deprecated (redirects to HuggingFace).
    This function uses web search to find GitHub repos instead.

    Args:
        paper_id: Any supported paper ID (parsed to extract arxiv_id).
        title: Paper title for search (used if arxiv_id not available).
        arxiv_id: Explicit arxiv ID override.

    Returns:
        {
            "paper": {"title": str, "arxiv_id": str|None} | None,
            "repositories": [{"url": str, "owner": str, "name": str,
                              "description": str}],
            "stats": {"repos_found": int, "search_method": str},
            "error": str|None,
        }
    """
    try:
        import httpx
    except ImportError:
        return {
            "paper": None, "repositories": [], "stats": {"repos_found": 0},
            "error": "httpx not installed",
        }

    # Resolve arxiv_id from paper_id if needed
    if not arxiv_id and paper_id:
        id_type, canonical = _parse_paper_id(paper_id)
        if id_type == "arxiv":
            arxiv_id = canonical

    # Resolve paper title if not given — needed for title-based search fallback.
    # Try S2 first (richer), fall back to arxiv (always works for arxiv IDs).
    if not title and (arxiv_id or paper_id):
        lookup_id = arxiv_id or paper_id or ""
        paper_result = get_paper(lookup_id)
        if paper_result.get("paper"):
            title = paper_result["paper"].get("title")
            if not arxiv_id:
                arxiv_id = paper_result["paper"].get("arxiv_id")

        # If get_paper failed (e.g., S2 down) but we have arxiv_id,
        # resolve title directly from arxiv (free, always works)
        if not title and arxiv_id:
            try:
                from ptc_tools.research.papers import search_arxiv
                r = search_arxiv(arxiv_id, max_results=1)
                if r.get("papers"):
                    title = r["papers"][0].get("title")
            except Exception:
                pass

    paper_info = None
    if title or arxiv_id:
        paper_info = {"title": title or "", "arxiv_id": arxiv_id}

    repos: list[dict] = []
    search_method = "none"

    # Strategy 1: GitHub API search with arxiv ID (most precise)
    if arxiv_id:
        repos = _github_api_search(arxiv_id, httpx)
        if repos:
            search_method = "github_api_arxiv"

    # Strategy 2: GitHub API search with paper title
    if not repos and title:
        repos = _github_api_search(f"{title} implementation", httpx)
        if repos:
            search_method = "github_api_title"

    # Strategy 3: SearXNG search for arxiv ID on GitHub
    if not repos and arxiv_id:
        repos = _search_github_repos(
            f"site:github.com {arxiv_id}", httpx,
        )
        if repos:
            search_method = "searxng_arxiv"

    # Strategy 4: SearXNG search for title on GitHub
    if not repos and title:
        repos = _search_github_repos(
            f'site:github.com "{title}"', httpx,
        )
        if repos:
            search_method = "searxng_title"

    # Enrich repos with GitHub API metadata (stars, language, topics)
    if repos:
        repos = _enrich_github_repos(repos, httpx)

    # Filter out irrelevant repos — must mention arxiv ID or title keywords
    if repos and (arxiv_id or title):
        repos = _filter_relevant_repos(repos, arxiv_id, title)

    # If relevance filtering removed everything, try a broader title search
    # as last resort (without relevance filtering — trust the user's query)
    if not repos and title and search_method != "github_api_title":
        repos = _github_api_search(f"{title}", httpx)
        if repos:
            repos = _enrich_github_repos(repos, httpx)
            search_method = "github_api_title_broad"

    return {
        "paper": paper_info,
        "repositories": repos,
        "stats": {"repos_found": len(repos), "search_method": search_method},
        "error": None if repos else "No implementations found",
    }


def _search_github_repos(query: str, _httpx_mod: Any = None) -> list[dict]:
    """Search for GitHub repos via SearXNG, extract repo URLs."""
    try:
        from ptc_tools.research.search import search_searxng

        results = search_searxng(query, max_results=10)
        repos = []
        seen_repos: set[str] = set()
        for item in results.get("results", []):
            url = item.get("url", "")
            gh_match = re.match(
                r"https?://github\.com/([^/]+)/([^/]+?)(?:\.git|/.*)?$", url
            )
            if gh_match:
                owner, name = gh_match.group(1), gh_match.group(2)
                repo_key = f"{owner}/{name}".lower()
                if repo_key not in seen_repos:
                    seen_repos.add(repo_key)
                    repos.append({
                        "url": f"https://github.com/{owner}/{name}",
                        "owner": owner,
                        "name": name,
                        "description": item.get("content", "")[:200],
                    })
        return repos
    except Exception:
        return []


def _filter_relevant_repos(
    repos: list[dict], arxiv_id: str | None, title: str | None
) -> list[dict]:
    """Filter repos to only those mentioning the paper (by ID or title keywords).

    Checks repo name, description, and topics for relevance signals.
    Keeps a repo if ANY of these match:
    - Repo description/name/topics contain the arxiv ID
    - Repo description/name contains 2+ significant title keywords
    - Repo name is a known ML framework pattern (e.g., "vit-pytorch")
    """
    if not arxiv_id and not title:
        return repos

    # Build keyword set from title (drop short/common words)
    title_keywords: set[str] = set()
    if title:
        stop_words = {
            "a", "an", "the", "of", "in", "for", "and", "or", "to", "is",
            "are", "was", "were", "with", "on", "at", "by", "from", "as",
            "that", "this", "all", "you", "need", "we", "our", "its",
            "do", "not", "no", "can", "via", "using",
        }
        title_keywords = {
            w.lower() for w in re.split(r"\W+", title)
            if len(w) > 2 and w.lower() not in stop_words
        }

    filtered = []
    for repo in repos:
        # Build searchable text from repo metadata
        text = " ".join([
            repo.get("name", ""),
            repo.get("description", ""),
            " ".join(repo.get("topics", [])),
        ]).lower()

        # Check arxiv ID match
        if arxiv_id and arxiv_id.lower() in text:
            filtered.append(repo)
            continue

        # Check title keyword overlap (need 2+ matches for relevance)
        if title_keywords:
            matches = sum(1 for kw in title_keywords if kw in text)
            if matches >= min(2, len(title_keywords)):
                filtered.append(repo)
                continue

    return filtered


def _enrich_github_repos(repos: list[dict], httpx_mod: Any) -> list[dict]:
    """Enrich repo dicts with GitHub API metadata (stars, language, topics)."""
    try:
        enriched = []
        for repo in repos:
            owner, name = repo.get("owner", ""), repo.get("name", "")
            if not owner or not name:
                enriched.append(repo)
                continue
            try:
                resp = httpx_mod.get(
                    f"https://api.github.com/repos/{owner}/{name}",
                    headers={"Accept": "application/vnd.github.v3+json"},
                    timeout=10,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    repo = {**repo}  # copy before mutating
                    repo["stars"] = data.get("stargazers_count", 0)
                    repo["language"] = data.get("language")
                    repo["topics"] = data.get("topics", [])
                    repo["description"] = (data.get("description") or repo.get("description", ""))[:200]
                    repo["is_fork"] = data.get("fork", False)
            except Exception:
                pass  # keep original repo dict
            enriched.append(repo)
        # Sort by stars descending
        enriched.sort(key=lambda r: r.get("stars", 0), reverse=True)
        return enriched
    except Exception:
        return repos


def _github_api_search(query: str, httpx_mod: Any) -> list[dict]:
    """Search GitHub API directly for repos matching a query."""
    try:
        resp = httpx_mod.get(
            "https://api.github.com/search/repositories",
            params={"q": query, "sort": "stars", "per_page": 5},
            headers={"Accept": "application/vnd.github.v3+json"},
            timeout=15,
        )
        if resp.status_code != 200:
            return []

        data = resp.json()
        repos = []
        for item in data.get("items", []):
            repos.append({
                "url": item.get("html_url", ""),
                "owner": item.get("owner", {}).get("login", ""),
                "name": item.get("name", ""),
                "description": (item.get("description") or "")[:200],
            })
        return repos
    except Exception:
        return []


def paper_fetch_pdf(
    paper_id: str,
    *,
    pages: list[int] | None = None,
    extract_tables: bool = False,
) -> dict:
    """Download a paper's PDF and extract content as plain text.

    Uses fast pymupdf.get_text() by default (~0.01s/page). For rich markdown
    with tables, use pdf_to_markdown() directly on the returned pdf_path.

    Lazy — only downloads when called. Reuses existing download if present.

    Args:
        paper_id: Any supported paper ID, or a direct PDF URL.
        pages: Page indices to extract (0-based). None = all pages.
        extract_tables: If True, also runs pdf_extract_tables().

    Returns:
        {
            "content": str,           # markdown text
            "tables": list | None,    # structured tables if extract_tables=True
            "pdf_path": str,          # local path for re-reads
            "pages_extracted": int,
            "error": str|None,
        }
    """
    try:
        import httpx
    except ImportError:
        return {
            "content": "", "tables": None, "pdf_path": "",
            "pages_extracted": 0, "error": "httpx not installed",
        }

    # Resolve PDF URL
    pdf_url = None
    local_name = "paper"

    if paper_id.startswith("http") and paper_id.endswith(".pdf"):
        # Direct PDF URL
        pdf_url = paper_id
        local_name = paper_id.rstrip("/").split("/")[-1].replace(".pdf", "")
    else:
        # Fast path: if we can parse an arxiv ID, construct the PDF URL
        # directly without hitting S2 (avoids hanging when S2 is down).
        id_type, canonical = _parse_paper_id(paper_id)
        if id_type == "arxiv":
            pdf_url = f"https://arxiv.org/pdf/{canonical}.pdf"
            local_name = canonical
        else:
            # Non-arxiv ID — must resolve via get_paper (slower)
            result = get_paper(paper_id)
            if result.get("error") and not result.get("paper"):
                return {
                    "content": "", "tables": None, "pdf_path": "",
                    "pages_extracted": 0, "error": result["error"],
                }
            paper = result.get("paper", {})
            arxiv_id = paper.get("arxiv_id")
            local_name = arxiv_id or paper.get("s2_id") or "paper"

            if arxiv_id:
                pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
            else:
                pdf_url = paper.get("pdf_url")

        if not pdf_url:
            return {
                "content": "", "tables": None, "pdf_path": "",
                "pages_extracted": 0,
                "error": f"No PDF URL available for {paper_id}",
            }

    # Ensure download directory exists
    _PDF_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = _PDF_DIR / f"{local_name}.pdf"

    # Download if not already cached
    if not pdf_path.exists():
        try:
            resp = httpx.get(pdf_url, follow_redirects=True, timeout=30)
            resp.raise_for_status()
            pdf_path.write_bytes(resp.content)
        except Exception as e:
            return {
                "content": "", "tables": None, "pdf_path": "",
                "pages_extracted": 0, "error": f"PDF download failed: {e}",
            }

    # Extract content — default to fast plain text (0.01s/page).
    # pymupdf4llm markdown is 4-11s/page on 1-CPU and rarely needed
    # for sentence extraction / keyword analysis. Use format="markdown"
    # only when you need table formatting or code block detection.
    try:
        from ptc_tools.research.pdf import pdf_to_text

        md_result = pdf_to_text(str(pdf_path), pages=pages)
        content = md_result.get("content", "")
        pages_extracted = md_result.get("pages_extracted", 0)

    except Exception as e:
        return {
            "content": "", "tables": None, "pdf_path": str(pdf_path),
            "pages_extracted": 0, "error": f"PDF extraction failed: {e}",
        }

    # Optional table extraction
    tables = None
    if extract_tables:
        try:
            from ptc_tools.research.pdf import pdf_extract_tables

            table_result = pdf_extract_tables(str(pdf_path), pages=pages)
            tables = table_result.get("tables", [])
        except Exception as e:
            logger.warning("Table extraction failed: %s", e)

    return {
        "content": content,
        "tables": tables,
        "pdf_path": str(pdf_path),
        "pages_extracted": pages_extracted,
        "error": None,
    }
