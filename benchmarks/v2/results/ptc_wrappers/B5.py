TASK_CODE = '''import requests, json
from xml.etree import ElementTree as ET

query = "YOLO object detection"
sources = {}

# 1. arXiv API
try:
    url = "http://export.arxiv.org/api/query"
    params = {"search_query": f"all:{query}", "max_results": 5, "sortBy": "relevance"}
    resp = requests.get(url, params=params, timeout=30)
    root = ET.fromstring(resp.text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    arxiv_results = []
    for entry in root.findall("atom:entry", ns):
        arxiv_results.append({
            "title": entry.findtext("atom:title", "", ns).strip().replace("\\n", " "),
            "link": entry.findtext("atom:id", "", ns),
            "date": entry.findtext("atom:published", "", ns)[:10],
        })
    sources["arxiv"] = arxiv_results
except Exception as e:
    sources["arxiv"] = f"Error: {e}"

# 2. DuckDuckGo Instant Answer API
try:
    resp = requests.get(
        "https://api.duckduckgo.com/",
        params={"q": query, "format": "json", "no_html": 1},
        timeout=15,
    )
    data = resp.json()
    ddg_results = []
    if data.get("AbstractText"):
        ddg_results.append({"type": "abstract", "text": data["AbstractText"][:300], "source": data.get("AbstractSource", "")})
    for topic in data.get("RelatedTopics", [])[:5]:
        if isinstance(topic, dict) and topic.get("Text"):
            ddg_results.append({"type": "related", "text": topic["Text"][:200], "url": topic.get("FirstURL", "")})
    sources["duckduckgo"] = ddg_results
except Exception as e:
    sources["duckduckgo"] = f"Error: {e}"

# 3. Wikipedia API
try:
    resp = requests.get(
        "https://en.wikipedia.org/api/rest_v1/page/summary/You_Only_Look_Once",
        timeout=15, headers={"User-Agent": "PTC-Benchmark/1.0"},
    )
    if resp.status_code == 200:
        data = resp.json()
        sources["wikipedia"] = {
            "title": data.get("title", ""),
            "extract": data.get("extract", "")[:400],
            "url": data.get("content_urls", {}).get("desktop", {}).get("page", ""),
        }
    else:
        sources["wikipedia"] = f"HTTP {resp.status_code}"
except Exception as e:
    sources["wikipedia"] = f"Error: {e}"

# Merge into unified summary
print(f"Multi-Source Research: '{query}'")
print(f"  Sources queried: {len(sources)}")
print()

if isinstance(sources.get("wikipedia"), dict):
    w = sources["wikipedia"]
    print(f"  WIKIPEDIA: {w['title']}")
    print(f"    {w['extract']}")
    print()

if isinstance(sources.get("arxiv"), list):
    print(f"  ARXIV ({len(sources['arxiv'])} papers):")
    for p in sources["arxiv"]:
        print(f"    [{p['date']}] {p['title'][:70]}")
        print(f"    {p['link']}")
    print()

if isinstance(sources.get("duckduckgo"), list):
    print(f"  DUCKDUCKGO ({len(sources['duckduckgo'])} results):")
    for r in sources["duckduckgo"]:
        print(f"    [{r['type']}] {r['text'][:100]}")
    print()

print("  (All data retrieved in a single PTC call — 1 tool call, 3 API requests)")
'''

import os, time, json, sys, io

# Ensure symlink exists
src = "/workspace/ptc-mcp-benchmark/benchmark-workspace"
dst = "/workspace/benchmark-workspace"
if not os.path.exists(dst):
    os.symlink(src, dst)

SEEDS = [42, 123, 456, 789, 2024, 31415]
_batch_results = []

# NOTE ON TIMING METHODOLOGY:
# Run 0 = "cold" PTC (first exec, pays import cost) — comparable to bash subprocess.
# Runs 1-5 = "warm" PTC (modules cached in sys.modules) — this IS PTC's real advantage:
# a persistent REPL that doesn't re-import on subsequent calls.
# The bash baseline spawns a fresh subprocess per run, always paying import cost.
# Both approaches are measured accurately for what they actually do.

for _run_idx, _seed in enumerate(SEEDS):
    # Capture stdout
    _old_stdout = sys.stdout
    sys.stdout = _captured = io.StringIO()

    _start = time.perf_counter()
    _success = True
    _error_msg = ""
    try:
        _ns = {"__builtins__": __builtins__}
        exec(TASK_CODE.replace("{seed}", str(_seed)), _ns)
    except Exception as _e:
        _success = False
        _error_msg = f"{type(_e).__name__}: {_e}"
    _elapsed_ms = (time.perf_counter() - _start) * 1000

    sys.stdout = _old_stdout
    _output = _captured.getvalue()

    _batch_results.append({
        "run": _run_idx,
        "seed": _seed,
        "wall_ms": round(_elapsed_ms, 1),
        "success": _success,
        "error": _error_msg,
        "output_chars": len(_output),
        "output": _output[:4096],
    })
    _status = "OK" if _success else f"FAIL: {_error_msg[:80]}"
    print(f"Run {_run_idx} (seed={_seed}): {_elapsed_ms:.0f}ms {_status} [{len(_output)} chars]")

# Write full results to file for host-side processing
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_B5.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")

