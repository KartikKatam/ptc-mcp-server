"""Tests for ptc_tools.research.pdf — PDF extraction."""

import shutil
from pathlib import Path

from ptc_tools.testing.runner import test

_TEST_PDF_DIR = Path("/tmp/ptc_test_pdfs")


@test(tags=["network", "slow"], timeout=60)
def test_pdf_to_markdown():
    """Download a real arxiv PDF and convert to markdown."""
    _TEST_PDF_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = _TEST_PDF_DIR / "test_attention.pdf"

    # Download if not cached
    if not pdf_path.exists():
        import httpx
        resp = httpx.get("https://arxiv.org/pdf/1706.03762.pdf",
                         follow_redirects=True, timeout=30)
        resp.raise_for_status()
        pdf_path.write_bytes(resp.content)

    from ptc_tools.research.pdf import pdf_to_markdown
    result = pdf_to_markdown(str(pdf_path), pages=[0, 1, 2])
    assert result.get("error") is None, f"PDF error: {result['error']}"
    assert len(result.get("content", "")) > 200, "Content too short"
    assert "attention" in result["content"].lower(), "Content doesn't mention 'attention'"


@test(tags=["network", "slow"], timeout=60)
def test_pdf_extract_tables():
    """Extract tables from a PDF."""
    _TEST_PDF_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = _TEST_PDF_DIR / "test_attention.pdf"

    # Reuse cached download
    if not pdf_path.exists():
        import httpx
        resp = httpx.get("https://arxiv.org/pdf/1706.03762.pdf",
                         follow_redirects=True, timeout=30)
        resp.raise_for_status()
        pdf_path.write_bytes(resp.content)

    from ptc_tools.research.pdf import pdf_extract_tables
    result = pdf_extract_tables(str(pdf_path), pages=[0, 1, 2, 3, 4])
    assert result.get("error") is None, f"Table extraction error: {result['error']}"
    assert isinstance(result.get("tables", []), list)
