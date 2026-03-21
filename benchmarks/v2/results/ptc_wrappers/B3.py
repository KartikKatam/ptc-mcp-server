TASK_CODE = '''import requests, tempfile, os

# Use a well-known, stable arXiv paper (Attention Is All You Need)
pdf_url = "https://arxiv.org/pdf/1706.03762v7"
resp = requests.get(pdf_url, timeout=60, headers={"User-Agent": "PTC-Benchmark/1.0"})

if resp.status_code != 200:
    print(f"ERROR: HTTP {resp.status_code} fetching PDF")
else:
    # Save to temp file
    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmp.write(resp.content)
    tmp.close()

    import pdfplumber
    with pdfplumber.open(tmp.name) as pdf:
        total_pages = len(pdf.pages)
        text_pages = []
        for i, page in enumerate(pdf.pages[:3]):
            text = page.extract_text() or ""
            text_pages.append(text)

    os.unlink(tmp.name)

    full_text = "\\n\\n---PAGE BREAK---\\n\\n".join(text_pages)
    print(f"PDF Extraction: {total_pages} total pages, extracted first 3")
    print(f"  PDF size: {len(resp.content):,} bytes")
    print(f"  Extracted text: {len(full_text):,} chars")
    print()
    # Show first 500 chars of each page
    for i, text in enumerate(text_pages):
        print(f"  Page {i+1} ({len(text)} chars):")
        print(f"    {text[:300]}...")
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
_results_path = f"/workspace/ptc-mcp-benchmark/results/ptc_batch_B3.json"
with open(_results_path, "w") as _f:
    json.dump(_batch_results, _f)
print(f"\nResults written to {_results_path}")
print(f"__RESULTS_FILE__:{_results_path}")

