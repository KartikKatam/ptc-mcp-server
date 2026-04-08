"""PTC Tools — composable codebase analysis library for AI agents.

Agents import these in ptc_execute calls to analyze codebases programmatically.
All functions return structured data (dicts/lists) that serialize to JSON.
Agents process in-container and print only the summary they need.

Modules:
    repomap      — tree-sitter + PageRank codebase mapping
    symbols      — symbol extraction and API surface analysis
    dependencies — call graphs, import cycles, change impact
    contracts    — env deps, shared state, side effect detection
    research     — HTTP fetch, content extraction, API lookup, PDF, synthesis

Quick start:
    from ptc_tools import catalog
    print(catalog())
"""

__version__ = "0.3.1"


def catalog() -> str:
    """Return concise API reference for all ptc_tools modules.

    Usage in ptc_execute:
        from ptc_tools import catalog
        print(catalog())
    """
    return _CATALOG


_CATALOG = """\
ptc_tools v0.3.1 — Codebase Analysis & Research Library
=============================================

REPOMAP (from ptc_tools.repomap import ...)
  build_graph(root, languages=None, exclude_dirs=None) -> dict
      Parse source files with tree-sitter, build file-level dependency graph.
  rank_files(graph, focus=None, top_n=None) -> list[dict]
      Rank files by architectural importance using PageRank.
  generate_map(root, budget=2000, focus=None, languages=None, exclude_dirs=None) -> dict
      One-liner: build graph → rank → fit to token budget.
  get_dependencies(graph, file_path) -> list[dict]
      Get everything a file depends on (upstream).
  get_dependents(graph, file_path) -> list[dict]
      Get everything that depends on a file (downstream / blast radius).
  find_clusters(graph, min_cluster_size=2) -> list[dict]
      Find clusters of tightly-coupled files via community detection.

SYMBOLS (from ptc_tools.symbols import ...)
  extract_symbols(file_path, language="python", include_private=False) -> list[dict]
      Extract all symbol definitions from a file.
  extract_imports(file_path, language="python") -> list[dict]
      Extract all import statements from a file.
  get_public_api(file_path, language="python") -> dict
      Extract the public API surface of a module (classes, functions, vars).
  diff_api(old_path, new_path, language="python") -> dict
      Diff public API between two file versions. Detects breaking changes.

DEPENDENCIES (from ptc_tools.dependencies import ...)
  call_graph(root, scope=None, max_depth=5) -> dict
      Build function-level call graph for Python code (via pyan3).
  import_cycles(root) -> list[list[str]]
      Detect circular import dependencies.
  change_impact(root, file_path, symbol_name=None) -> dict
      Estimate impact of changing a file/symbol (static + git history).

CONTRACTS (from ptc_tools.contracts import ...)
  find_env_deps(root) -> list[dict]
      Find all environment variable and path dependencies.
  find_shared_state(root) -> list[dict]
      Find module-level mutable state that could cause issues.
  find_init_ordering(root) -> dict
      Detect implicit module initialization ordering requirements.
  find_side_effects(file_path) -> list[dict]
      Classify functions by their side effects (pure/impure).

RESEARCH — FETCH (from ptc_tools.research import ...)
  fetch_and_extract(url, output_format="markdown") -> dict
      Fetch URL with retry, extract clean text (trafilatura → inscriptis fallback).
  fetch_parallel(urls, max_concurrent=5, timeout=15) -> list[dict]
      Fetch multiple URLs concurrently with per-URL retry and error isolation.
  fetch_structured(url) -> dict
      Fetch URL, try JSON-LD/microdata first, fall back to trafilatura.

RESEARCH — DOCS (from ptc_tools.research import ...)
  lookup_api(library, symbol="") -> dict
      Extract API signature + docstring from installed package (via griffe).
  list_api(library, include_private=False) -> dict
      List all public symbols in a library with signatures.
  lookup_devdocs(slug, query) -> dict
      Search devdocs.io for library documentation.

RESEARCH — PDF (from ptc_tools.research import ...)
  pdf_to_markdown(filepath, pages=None) -> dict
      Convert PDF to markdown preserving tables and code blocks (pymupdf4llm).
  pdf_extract_tables(filepath, pages=None) -> dict
      Extract just tables from PDF as structured data (pdfplumber).

RESEARCH — SEARCH (from ptc_tools.research import ...)
  web_search(query, max_results=10, engines=None, time_range=None) -> dict
      Search the web from inside PTC. Auto-routes to best available backend:
      SearXNG (free, local) → Tavily (paid, cloud). Returns unified schema.
  search_searxng(query, max_results=10, engines=None, time_range=None) -> dict
      Search via local SearXNG instance (242+ engines, free, unlimited).
      Requires running SearXNG container. Set SEARXNG_URL env var.
  search_tavily(query, search_depth="basic", max_results=5) -> dict
      Search web via Tavily API. Requires TAVILY_API_KEY env var.

RESEARCH — PAPERS (from ptc_tools.research import ...)
  paper_search(query, max_results=10, backend=None, categories=None, year=None) -> dict
      Unified search across arxiv + Semantic Scholar. Merges + deduplicates
      by arxiv_id. Ranks by citation count. backend="arxiv"|"s2"|None (both).
  search_arxiv(query, max_results=10, sort_by="relevance", categories=None) -> dict
      Direct arxiv search. Free, no key. Rate limited (1 req/3s auto-enforced).
      Categories: arxiv codes like "cs.CV", "cs.RO", "cs.AI".
  search_semantic_scholar(query, max_results=10, fields_of_study=None, year=None) -> dict
      Direct Semantic Scholar search. Free. Optional S2_API_KEY for higher limits.
  get_paper(paper_id) -> dict
      Fetch single paper by arxiv ID ("2301.00001"), S2 ID, DOI, or URL.
      Tries S2 first (richer metadata), falls back to arxiv.
  citation_graph(paper_id, direction="both", depth=1, max_papers_per_level=20) -> dict
      Citation graph traversal via Semantic Scholar. direction: "citations"
      (papers citing this), "references" (papers this cites), or "both".
      Depth=1 recommended. Returns {seed, citations, references, stats}.
  related_papers(paper_id, max_results=10) -> dict
      Embedding-based related paper discovery (S2 recommendations API).
      Not citation-based — finds papers in the same semantic space.
  paper_to_code(paper_id=None, title=None, arxiv_id=None) -> dict
      Find code implementations via SearXNG + GitHub API. Returns repos
      enriched with stars, language, topics. Sorted by stars descending.
  paper_fetch_pdf(paper_id, pages=None, extract_tables=False) -> dict
      Download paper PDF and extract to markdown. Lazy — only fetches when
      called. Reuses cached downloads. Caps at 30 pages.

RESEARCH — EXTRACT (from ptc_tools.research import ...)
  extract_clean(html, url="", output_format="markdown") -> str
      Extract clean article text from HTML (trafilatura).
  extract_tables(html) -> str
      Extract text preserving tables/lists as aligned columns (inscriptis).
  extract_css(html, selector) -> list[str]
      Extract text from HTML elements matching CSS selector (selectolax).
  extract_metadata(html, url="") -> dict
      Extract JSON-LD, microdata, OpenGraph from HTML (extruct).

RESEARCH — SYNTHESIS (from ptc_tools.research import ...)
  dedup_by_url(findings) -> dict
      Deduplicate findings by URL, count multi-source overlap.
  dedup_by_content(findings, threshold=80) -> dict
      Fuzzy-deduplicate by content similarity (rapidfuzz).
  score_confidence(source_type, corroboration_count=1, ...) -> dict
      Calculate confidence score with source hierarchy + adjustments.
  measure_tokens(text) -> int
      Count tokens (tiktoken, falls back to estimate).
  build_comparison(items, columns=None) -> str
      Build markdown comparison table from structured data.

RESEARCH — CACHE (from ptc_tools.research import ...)
  cache_lookup(query, library="", version="") -> dict
      Check existing research cache (exact match + keyword overlap).
  cache_write(topic, findings, metadata) -> dict
      Write research file + update index atomically.

RESEARCH — PERSPECTIVE (from ptc_tools.research import ...)
  discover_perspectives(topic, fetch_fn, num_related=3) -> dict
      STORM-style perspective discovery. Returns prompt for LLM (not results).

RESEARCH — PIPELINES (from ptc_tools.research import ...)
  Two-phase contract: use WebSearch for discovery (entity names + URLs),
  then hand those to pipeline functions for extraction + synthesis.

  search_and_collect(queries, max_per_query=10) -> dict
      Batch multiple search queries, auto-dedup URLs, track which queries
      each URL appeared in. Returns {urls, ranked (by cross-query overlap)}.
  fetch_and_map(sources, max_concurrent=8, timeout=20) -> dict
      Parallel fetch with name mapping. Handles URL redirects by matching
      on path suffix. Returns {content, stats, warnings}.
  extract_sentences(text, keywords, dedup_threshold=70) -> list[dict]
      Keyword-filtered sentence extraction with built-in rapidfuzz dedup.
      Best for advice, tips, practices. Returns [{text, keywords, keyword_count}].
  extract_paragraphs(text, keywords, context_chars=500) -> list[dict]
      Keyword-filtered paragraph extraction. Preserves multi-sentence blocks.
      Best for setup instructions, code examples, explanations.
  known_entity_search(content, entities, context_chars=200) -> dict
      Search for known names across fetched sources. Most reliable extraction
      pattern: WebSearch discovers entities, this does targeted lookup.
      Returns {entities: {name: {source_count, contexts}}, by_consensus}.
  categorize(items, keyword_dict, warn_threshold=0.25, fuzzy=False) -> dict
      Keyword bucketing with validation gates. Warns if >25% uncategorized.
      Returns {categorized, uncategorized, stats, warnings}.
  parse_releases(text, fmt="github") -> dict
      Parse changelog into structured versions. Supports "github" and
      "keepachangelog" formats. Returns {releases: [{version, added, fixed, ...}]}.
  extract_sections(text, patterns, max_chars=800, fallback=True) -> dict
      Heading-based section extraction with fallback chain:
      exact → case-insensitive → first heading containing keyword.

RESEARCH — RECIPES (from ptc_tools.research import ...)
  Two-pass pipeline. Agent provides judgment, tool provides mechanics.

  research_discover(queries, max_results_per_query=10) -> dict
      Pass 1: Batch search queries via SearXNG, dedup URLs across queries,
      return ranked results with snippets. No fetching — just search.
      Returns {results: [{url, title, snippet, query_count, queries}], stats}.

  research_extract(sources, sections=None, entities=None) -> dict
      Pass 2: Fetch selected sources, extract what the agent wants.
      Agent picks URLs from discovery results + specifies extraction targets.
      - sources: {name: url} — agent selects which URLs to fetch
      - sections: heading patterns to extract (e.g., ["Performance", "Migration"])
      - entities: names to search across sources (e.g., ["FastAPI", "Django"])
      Returns {content, sections, entities, entity_consensus, stats}.

RESEARCH — CONFIDENCE (from ptc_tools.research import ...)
  score_claim(claim_text, supporting_sources, total_sources, weights=...) -> tuple
      Score a single claim: returns (confidence, signals, agreement).
      Single-source capped at 0.5. Weights: (corr, rank, depth, freshness).
  cluster_sentences_to_claims(sentences, similarity_threshold=75) -> list[dict]
      Group near-duplicate sentences into claims via rapidfuzz clustering.
      Returns [{text, source_urls, sentence_count, keywords}].

RECIPES — CODEBASE (from ptc_tools.recipes import ...)
  Two-pass codebase analysis. Discover structure, then extract per-file details.

  codebase_discover(root, focus=None, languages=None, exclude_dirs=None, top_n=30) -> dict
      Pass 1: Build dependency graph, rank files by PageRank, find clusters.
      Returns {ranked_files: [{file, rank, score, in_degree, out_degree}],
      clusters, language_stats, graph, stats}.

  codebase_extract(root, files, symbols=True, dependencies=True, side_effects=False, graph=None) -> dict
      Pass 2: Deep per-file analysis of agent-selected files.
      Pass graph= from discovery to skip rebuild.
      Returns {files: {path: {symbols, public_api, dependencies, dependents}}, stats}.

RECIPES — PAPER (from ptc_tools.recipes import ...)
  Two-pass paper research. Discover papers, then extract content.

  paper_discover(queries, max_results=10, categories=None, year=None) -> dict
      Pass 1: Search arxiv + Semantic Scholar, merge + dedup by arxiv_id.
      Returns {papers: [{arxiv_id, title, abstract, citation_count, year,
      authors, query_count}], stats, errors}.

  paper_extract(paper_ids, sections=None, citations=False, code=False, max_pages=30) -> dict
      Pass 2: Fetch PDFs, extract text/sections, citation graph, code repos.
      Returns {papers: {id: {full_text, sections, citations, code_repos}}, stats}.

RECIPES — API (from ptc_tools.recipes import ...)
  Two-pass API surface analysis. Discover symbols, then extract details.

  api_discover(libraries, include_private=False) -> dict
      Pass 1: List all symbols per library with kind + signature (via griffe).
      Returns {libraries: {lib: {symbols, symbol_count}}, stats}.

  api_extract(library, symbols) -> dict
      Pass 2: Detailed signatures + docstrings for selected symbols.
      Returns {library, symbols: {name: {found, kind, signature, parameters,
      return_type, docstring}}, stats}.

RECIPES — IMPACT (from ptc_tools.recipes import ...)
  Two-pass change impact analysis. Discover blast radius, then extract details.

  impact_discover(root, changed_files) -> dict
      Pass 1: Blast radius per changed file — dependents, test coverage, risk.
      Returns {changes: {path: {direct_dependents, transitive_count, test_files,
      risk_level}}, affected_clusters, total_affected_files, stats}.

  impact_extract(root, files, call_graphs=True, shared_state=True, env_deps=True, side_effects=False) -> dict
      Pass 2: Deep dependency analysis — call graphs, shared state, env deps.
      Returns {files: {path: {call_graph, shared_state, env_deps, side_effects}},
      import_cycles, stats}.
"""
