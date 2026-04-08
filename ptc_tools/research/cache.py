"""Research cache: keyword lookup + atomic write with index management."""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)


def cache_lookup(
    query: str,
    library: str = "",
    version: str = "",
    research_dir: str = ".claude/research",
    max_keyword_results: int = 5,
) -> dict:
    """Check if existing research covers this query.

    Stage 1: Exact key match on {library}-{version} against index entries.
    Stage 2: Keyword overlap scoring — splits query into words and scores
    each entry by word overlap percentage. This is a cheap heuristic, not
    semantic search.

    Args:
        query: The research query.
        library: Optional library name for exact key match.
        version: Optional version for exact key match.
        research_dir: Path to research directory.
        max_keyword_results: Max keyword matches to return.

    Returns:
        {"hit": bool, "partial": bool, "exact_match": dict|None,
         "keyword_matches": list[dict],
         "recommendation": "reuse"|"partial"|"new_research"}
    """
    index_path = os.path.join(research_dir, "_index.json")
    if not os.path.exists(index_path):
        return {
            "hit": False, "partial": False, "exact_match": None,
            "keyword_matches": [], "recommendation": "new_research",
        }

    try:
        with open(index_path) as f:
            index = json.load(f)
    except (json.JSONDecodeError, OSError):
        return {
            "hit": False, "partial": False, "exact_match": None,
            "keyword_matches": [], "recommendation": "new_research",
        }

    entries = index.get("entries", index.get("persistent", []))

    # Stage 1: exact key match
    if library and version:
        exact_key = f"{library}-{version}".lower()
        for entry in entries:
            entry_topic = entry.get("topic", entry.get("id", "")).lower()
            if exact_key in entry_topic:
                return {
                    "hit": True, "partial": False, "exact_match": entry,
                    "keyword_matches": [], "recommendation": "reuse",
                }

    # Stage 2: keyword overlap scoring
    query_words = set(query.lower().split())
    scored: list[dict] = []
    for entry in entries:
        entry_words: set[str] = set()
        for field in ["topic", "id", "keywords"]:
            val = entry.get(field, "")
            if isinstance(val, list):
                entry_words.update(w.lower() for w in val)
            elif isinstance(val, str):
                entry_words.update(val.lower().split())

        overlap = len(query_words & entry_words)
        if overlap > 0:
            score = overlap / max(len(query_words), 1)
            scored.append({**entry, "_relevance": round(score, 2)})

    scored.sort(key=lambda x: x["_relevance"], reverse=True)
    top = scored[:max_keyword_results]

    if top and top[0]["_relevance"] > 0.6:
        return {
            "hit": True, "partial": False, "exact_match": None,
            "keyword_matches": top, "recommendation": "reuse",
        }
    elif top and top[0]["_relevance"] > 0.3:
        return {
            "hit": False, "partial": True, "exact_match": None,
            "keyword_matches": top, "recommendation": "partial",
        }

    return {
        "hit": False, "partial": False, "exact_match": None,
        "keyword_matches": top, "recommendation": "new_research",
    }


def cache_write(
    topic: str,
    findings: dict,
    metadata: dict,
    research_dir: str = ".claude/research",
) -> dict:
    """Write research file and update index atomically.

    Uses tempfile + os.replace for crash-safe writes.

    Args:
        topic: Research topic (becomes filename slug).
        findings: The research content dict.
        metadata: {"confidence": float, "sources_used": list, "requested_by": str}

    Returns:
        {"path": str, "indexed": bool, "error": str|None}
    """
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")
    file_path = os.path.join(research_dir, f"{slug}.json")

    research_file = {
        "meta": {
            "research_id": slug,
            "topic": topic,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            **metadata,
        },
        **findings,
    }

    # Atomic write: research file
    os.makedirs(research_dir, exist_ok=True)
    tmp_path = file_path + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(research_file, f, indent=2, default=str)
    os.replace(tmp_path, file_path)

    # Atomic write: index upsert
    index_path = os.path.join(research_dir, "_index.json")
    try:
        if os.path.exists(index_path):
            with open(index_path) as f:
                index = json.load(f)
        else:
            index = {"entries": []}

        entries_key = "entries" if "entries" in index else "persistent"
        entries = index.get(entries_key, [])

        # Upsert
        existing_idx = next(
            (i for i, e in enumerate(entries) if e.get("id", e.get("topic", "")) == slug),
            None,
        )
        entry = {
            "id": slug,
            "topic": topic,
            "confidence": metadata.get("confidence", 0.5),
            "completed_at": research_file["meta"]["completed_at"],
            "path": file_path,
        }
        if existing_idx is not None:
            entries[existing_idx] = entry
        else:
            entries.append(entry)

        index[entries_key] = entries
        tmp_idx = index_path + ".tmp"
        with open(tmp_idx, "w") as f:
            json.dump(index, f, indent=2, default=str)
        os.replace(tmp_idx, index_path)

        return {"path": file_path, "indexed": True, "error": None}

    except Exception as e:
        return {"path": file_path, "indexed": False, "error": str(e)}
