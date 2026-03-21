TASK_CODE = '''import requests
from xml.etree import ElementTree as ET

url = "http://export.arxiv.org/api/query"
params = {
    "search_query": "all:real-time perception AND (cat:cs.CV OR cat:cs.RO)",
    "start": 0,
    "max_results": 15,
    "sortBy": "submittedDate",
    "sortOrder": "descending",
}
resp = requests.get(url, params=params, timeout=30)
root = ET.fromstring(resp.text)
ns = {"atom": "http://www.w3.org/2005/Atom"}

papers = []
for entry in root.findall("atom:entry", ns):
    title = entry.findtext("atom:title", "", ns).strip().replace("\\n", " ")
    authors = [a.findtext("atom:name", "", ns) for a in entry.findall("atom:author", ns)]
    published = entry.findtext("atom:published", "", ns)[:10]
    abstract = entry.findtext("atom:summary", "", ns).strip()[:200]
    link = entry.findtext("atom:id", "", ns)
    categories = [c.get("term", "") for c in entry.findall("atom:category", ns)]
    papers.append({
        "title": title,
        "authors": authors[:3],
        "date": published,
        "abstract_preview": abstract,
        "link": link,
        "categories": categories,
    })

print(f"arXiv Search: 'real-time perception' in cs.CV/cs.RO — {len(papers)} results")
for i, p in enumerate(papers, 1):
    authors_str = ", ".join(p["authors"])
    if len(p["authors"]) > 3:
        authors_str += " et al."
    print(f"  {i:>2}. [{p['date']}] {p['title'][:80]}")
    print(f"      Authors: {authors_str}")
    print(f"      {p['link']}")
    print()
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_B1.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")

