"""Shared tree-sitter parser management.

Handles grammar loading, caching, file walking, and common query patterns.
Private module — not part of the public API.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Iterator

import tree_sitter

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Language configuration
# ---------------------------------------------------------------------------

LANGUAGE_EXTENSIONS: dict[str, list[str]] = {
    "python": [".py"],
    "javascript": [".js", ".jsx", ".mjs"],
    "typescript": [".ts", ".tsx"],
}

EXCLUDE_DIRS_DEFAULT: list[str] = [
    "node_modules", ".venv", "venv", "__pycache__", ".git",
    ".tox", "dist", "build", ".eggs", ".mypy_cache", ".ruff_cache",
    ".pytest_cache", "egg-info",
]

# Reverse map: extension → language
_EXT_TO_LANG: dict[str, str] = {}
for _lang, _exts in LANGUAGE_EXTENSIONS.items():
    for _ext in _exts:
        _EXT_TO_LANG[_ext] = _lang

# ---------------------------------------------------------------------------
# Grammar + parser caching
# ---------------------------------------------------------------------------

_language_cache: dict[str, tree_sitter.Language] = {}
_parser_cache: dict[str, tree_sitter.Parser] = {}


def get_language(language: str) -> tree_sitter.Language:
    """Load and cache a tree-sitter language grammar.

    Raises ImportError if the grammar package is not installed.
    """
    if language in _language_cache:
        return _language_cache[language]

    if language == "python":
        import tree_sitter_python
        lang = tree_sitter.Language(tree_sitter_python.language())
    elif language == "javascript":
        import tree_sitter_javascript
        lang = tree_sitter.Language(tree_sitter_javascript.language())
    elif language == "typescript":
        import tree_sitter_typescript
        lang = tree_sitter.Language(tree_sitter_typescript.language_typescript())
    else:
        raise ValueError(f"Unsupported language: {language!r}")

    _language_cache[language] = lang
    return lang


def get_parser(language: str) -> tree_sitter.Parser:
    """Get a cached tree-sitter parser for the given language."""
    if language in _parser_cache:
        return _parser_cache[language]

    parser = tree_sitter.Parser(get_language(language))
    _parser_cache[language] = parser
    return parser


def parse_file(file_path: str, language: str | None = None) -> tree_sitter.Tree | None:
    """Parse a single file with tree-sitter.

    Args:
        file_path: Absolute path to the source file.
        language: Language to use. Auto-detected from extension if None.

    Returns:
        Parsed tree, or None if the file can't be read or parsed.
    """
    if language is None:
        ext = Path(file_path).suffix
        language = _EXT_TO_LANG.get(ext)
        if language is None:
            return None

    try:
        source = Path(file_path).read_bytes()
    except (OSError, UnicodeDecodeError) as e:
        logger.warning("Cannot read %s: %s", file_path, e)
        return None

    # Skip binary files (heuristic: null bytes in first 8KB)
    if b"\x00" in source[:8192]:
        logger.debug("Skipping binary file: %s", file_path)
        return None

    try:
        parser = get_parser(language)
        return parser.parse(source)
    except Exception as e:
        logger.warning("Parse error in %s: %s", file_path, e)
        return None


def read_file_text(file_path: str) -> str | None:
    """Read file as text, returning None on failure."""
    try:
        return Path(file_path).read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        logger.warning("Cannot read %s: %s", file_path, e)
        return None


def read_file_bytes(file_path: str) -> bytes | None:
    """Read file as bytes, returning None on failure."""
    try:
        return Path(file_path).read_bytes()
    except OSError as e:
        logger.warning("Cannot read %s: %s", file_path, e)
        return None


# ---------------------------------------------------------------------------
# File walking
# ---------------------------------------------------------------------------


def walk_files(
    root: str,
    languages: list[str] | None = None,
    exclude_dirs: list[str] | None = None,
) -> Iterator[tuple[str, str]]:
    """Walk a directory tree and yield source files matching the given languages.

    Args:
        root: Root directory (absolute path).
        languages: Languages to include. Default: ["python"].
        exclude_dirs: Directory names to skip.

    Yields:
        (relative_path, language) tuples, where relative_path is relative to root.
    """
    if languages is None:
        languages = ["python"]
    if exclude_dirs is None:
        exclude_dirs = EXCLUDE_DIRS_DEFAULT

    exclude_set = set(exclude_dirs)

    # Build extension set for the requested languages
    target_exts: set[str] = set()
    for lang in languages:
        exts = LANGUAGE_EXTENSIONS.get(lang)
        if exts:
            target_exts.update(exts)

    root_path = Path(root).resolve()

    for dirpath, dirnames, filenames in os.walk(root_path):
        # Prune excluded directories (modifying dirnames in-place)
        dirnames[:] = [
            d for d in dirnames
            if d not in exclude_set and not d.endswith(".egg-info")
        ]

        for filename in filenames:
            ext = Path(filename).suffix
            if ext in target_exts:
                full_path = Path(dirpath) / filename
                rel_path = str(full_path.relative_to(root_path))
                lang = _EXT_TO_LANG[ext]
                yield rel_path, lang


# ---------------------------------------------------------------------------
# Node text extraction
# ---------------------------------------------------------------------------


def node_text(node: tree_sitter.Node, source: bytes) -> str:
    """Extract the text of a tree-sitter node from source bytes."""
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")
