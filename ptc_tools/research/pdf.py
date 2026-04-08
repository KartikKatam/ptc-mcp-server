"""PDF extraction — pymupdf for fast text, pymupdf4llm for rich markdown."""

from __future__ import annotations

import logging
import signal
from typing import Any

logger = logging.getLogger(__name__)

_PYMUPDF4LLM_TIMEOUT = 20  # seconds — pymupdf4llm is 4-11s/page on 1-CPU


class _Timeout(Exception):
    pass


def _timeout_handler(signum: int, frame: Any) -> None:
    raise _Timeout("pymupdf4llm timed out")


def pdf_to_text(
    filepath: str, pages: list[int] | None = None,
) -> dict:
    """Fast plain-text extraction from PDF via pymupdf.

    ~1000x faster than pymupdf4llm (0.1s for 15 pages vs 97s).
    Loses table formatting and code block detection, but good enough
    for keyword extraction and sentence-level analysis.

    Args:
        filepath: Path to the PDF file.
        pages: Optional list of zero-based page indices to extract.

    Returns:
        {"content": str, "pages_extracted": int, "format": "text", "error": str|None}
    """
    try:
        import pymupdf
    except ImportError:
        return {"content": "", "pages_extracted": 0, "format": "text",
                "error": "pymupdf not installed"}

    try:
        doc = pymupdf.open(filepath)
        target = pages if pages is not None else list(range(len(doc)))
        text_parts = []
        for i in target:
            if 0 <= i < len(doc):
                text_parts.append(doc[i].get_text())
        doc.close()

        content = "\n\n".join(text_parts)
        return {
            "content": content,
            "pages_extracted": len(target),
            "format": "text",
            "error": None,
        }
    except Exception as e:
        return {"content": "", "pages_extracted": 0, "format": "text", "error": str(e)}


def pdf_to_markdown(
    filepath: str, pages: list[int] | None = None,
    *, timeout: int = _PYMUPDF4LLM_TIMEOUT,
) -> dict:
    """Convert PDF to markdown with timeout + fallback to plain text.

    Tries pymupdf4llm first (rich markdown with tables/code blocks).
    If it times out or fails, falls back to pymupdf.get_text() (fast plain text).

    On 1-CPU containers, pymupdf4llm takes 4-11s per page depending on
    PDF complexity. The timeout prevents hangs on complex papers.

    Args:
        filepath: Path to the PDF file.
        pages: Optional list of zero-based page indices to extract.
        timeout: Max seconds for pymupdf4llm before falling back to plain text.

    Returns:
        {"content": str, "pages_extracted": int, "format": "markdown"|"text",
         "error": str|None, "fallback_used": bool}
    """
    # Try pymupdf4llm with timeout
    try:
        import pymupdf4llm
    except ImportError:
        # No pymupdf4llm — go straight to plain text
        result = pdf_to_text(filepath, pages)
        result["fallback_used"] = True
        return result

    try:
        kwargs: dict[str, Any] = {}
        if pages is not None:
            kwargs["pages"] = pages

        # Set alarm-based timeout (Unix only, works in PTC containers)
        old_handler = signal.signal(signal.SIGALRM, _timeout_handler)
        signal.alarm(timeout)
        try:
            md = pymupdf4llm.to_markdown(filepath, **kwargs)
        finally:
            signal.alarm(0)  # cancel alarm
            signal.signal(signal.SIGALRM, old_handler)

        page_count = len(pages) if pages else -1
        return {
            "content": md,
            "pages_extracted": page_count,
            "format": "markdown",
            "error": None,
            "fallback_used": False,
        }
    except _Timeout:
        logger.warning(
            "pymupdf4llm timed out after %ds on %s — falling back to plain text",
            timeout, filepath,
        )
        result = pdf_to_text(filepath, pages)
        result["fallback_used"] = True
        result["error"] = f"pymupdf4llm timed out after {timeout}s, used plain text fallback"
        return result
    except Exception as e:
        # pymupdf4llm crashed — fall back to plain text
        logger.warning("pymupdf4llm failed: %s — falling back to plain text", e)
        result = pdf_to_text(filepath, pages)
        result["fallback_used"] = True
        return result


def pdf_extract_tables(
    filepath: str, pages: list[int] | None = None,
) -> dict:
    """Extract just the tables from a PDF using pdfplumber.

    Surgical tool for structured data extraction from PDF specs, comparison
    tables, parameter tables, etc.

    Args:
        filepath: Path to the PDF file.
        pages: Optional list of zero-based page indices to scan.

    Returns:
        {"tables": list[list[list[str]]], "pages_scanned": int, "error": str|None}
        Structure: tables[page_idx][table_idx][row_idx] = list of cell strings.
    """
    try:
        import pdfplumber
    except ImportError:
        return {"tables": [], "pages_scanned": 0,
                "error": "pdfplumber not installed"}

    try:
        all_tables: list[list[list[str]]] = []

        with pdfplumber.open(filepath) as pdf:
            target_pages = (
                [pdf.pages[i] for i in pages if i < len(pdf.pages)]
                if pages
                else pdf.pages
            )

            for page in target_pages:
                page_tables = page.extract_tables()
                if page_tables:
                    cleaned = [
                        [[cell or "" for cell in row] for row in table]
                        for table in page_tables
                    ]
                    all_tables.extend(cleaned)

        return {
            "tables": all_tables,
            "pages_scanned": len(target_pages) if 'target_pages' in dir() else 0,
            "error": None,
        }
    except Exception as e:
        return {"tables": [], "pages_scanned": 0, "error": str(e)}
