# SearXNG for PTC

Local metasearch engine that gives PTC containers web search capability.

## Quick Start

```bash
docker run -d -p 8888:8080 \
    -v "$(pwd)/settings.yml:/etc/searxng/settings.yml:ro" \
    --name searxng \
    searxng/searxng
```

## Verify

```bash
curl 'http://localhost:8888/search?q=test&format=json' | python -m json.tool | head -20
```

## Usage from PTC

```python
from ptc_tools.research import web_search

# Auto-routes to SearXNG if running
results = web_search("python async patterns 2026")
for r in results["results"]:
    print(f"{r['title']}: {r['url']}")
```

## Configuration

- `settings.yml` — engine list, rate limits, JSON format toggle
- `SEARXNG_URL` env var in PTC containers (default: `http://localhost:8888`)
- Rate limiter disabled for local use. Do NOT expose to public internet.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `403 Forbidden` on `format=json` | Ensure `search.formats: [html, json]` in settings.yml |
| Connection refused | Container not running: `docker start searxng` |
| Empty results | Upstream engine rate-limited. Try `engines=bing,duckduckgo` |
| Slow responses | Reduce active engines in settings.yml |
