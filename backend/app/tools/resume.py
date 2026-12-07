"""
Resume parsing tool: extract plain text from PDF or TXT files.
Uses pypdf for PDF extraction.
"""
from __future__ import annotations

import io
import logging

from app.tools.registry import tool_registry

logger = logging.getLogger(__name__)

_MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


@tool_registry.register
def parse_resume(file_bytes: bytes, filename: str) -> str:
    """Extract plain text from a resume PDF or TXT file.

    file_bytes: Raw bytes of the uploaded file.
    filename: Original filename (used to detect format via extension).
    """
    if len(file_bytes) > _MAX_FILE_SIZE:
        return "ERROR: File exceeds 5 MB size limit."

    fname = filename.lower()
    try:
        if fname.endswith(".pdf"):
            return _parse_pdf(file_bytes)
        elif fname.endswith(".txt") or fname.endswith(".md"):
            return file_bytes.decode("utf-8", errors="replace")
        else:
            # Try PDF first, fall back to text
            try:
                return _parse_pdf(file_bytes)
            except Exception:
                return file_bytes.decode("utf-8", errors="replace")
    except Exception as exc:
        logger.warning("parse_resume failed: %s", exc)
        return f"ERROR: Could not parse resume — {exc}"


def _parse_pdf(file_bytes: bytes) -> str:
    """Extract text from PDF bytes using pypdf."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(file_bytes))
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text)
    full_text = "\n".join(pages)
    logger.info("parse_resume: extracted %d chars from PDF (%d pages)", len(full_text), len(reader.pages))
    return full_text


def parse_resume_sync(file_bytes: bytes, filename: str) -> str:
    """Synchronous wrapper for use outside the tool-call loop (e.g. intake)."""
    return parse_resume(file_bytes, filename)
