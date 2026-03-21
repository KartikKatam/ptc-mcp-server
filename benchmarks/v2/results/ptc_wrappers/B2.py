TASK_CODE = '''import requests
from xml.etree import ElementTree as ET

feeds = {
    "cs.CV": "https://rss.arxiv.org/rss/cs.CV",
    "cs.RO": "https://rss.arxiv.org/rss/cs.RO",
}
all_papers = []
raw_total = 0

for category, url in feeds.items():
    resp = requests.get(url, timeout=30)
    raw_total += len(resp.text)
    root = ET.fromstring(resp.text)

    for item in root.iter("item"):
        title = item.findtext("title", "").strip()
        link = item.findtext("link", "").strip()
        if title and link:
            all_papers.append({"category": category, "title": title, "link": link})

print(f"arXiv RSS Feed Summary")
print(f"  Raw RSS data: {raw_total:,} chars")
print(f"  Papers found: {len(all_papers)}")
print()
for cat in ["cs.CV", "cs.RO"]:
    cat_papers = [p for p in all_papers if p["category"] == cat]
    print(f"  {cat} ({len(cat_papers)} papers):")
    for p in cat_papers[:10]:
        print(f"    - {p['title'][:80]}")
    if len(cat_papers) > 10:
        print(f"    ... and {len(cat_papers) - 10} more")
    print()

output_size = len("\\n".join(f"{p['title']} {p['link']}" for p in all_papers))
print(f"  Compression: {raw_total:,} chars -> {output_size:,} chars ({output_size/raw_total*100:.1f}%)")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_B2.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")

