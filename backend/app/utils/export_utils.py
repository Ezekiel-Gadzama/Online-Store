"""Utilities for exporting content as TXT/PDF and extracting text from uploaded files."""
import io
import os
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.enums import TA_LEFT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from app.supply.templates_lib import strip_unfilled_extra_placeholders

_PDF_FONT_NAME = "ExportUnicodeSans"
_ASSETS_FONT = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "DejaVuSans.ttf"


@lru_cache(maxsize=1)
def _resolve_unicode_pdf_font_path() -> Path | None:
    """TTF that covers Cyrillic; bundled DejaVu optional, then Linux/Windows system fonts."""
    candidates = [
        _ASSETS_FONT,
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
    ]
    if sys.platform == "win32":
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        candidates.extend(
            [
                windir / "Fonts" / "arial.ttf",
                windir / "Fonts" / "segoeui.ttf",
                windir / "Fonts" / "calibri.ttf",
            ]
        )
    for path in candidates:
        if path.is_file():
            return path
    return None


def _unicode_pdf_font_name() -> str:
    path = _resolve_unicode_pdf_font_path()
    if path is None:
        return "Helvetica"
    if _PDF_FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(_PDF_FONT_NAME, str(path)))
    return _PDF_FONT_NAME


def extract_text_from_file(content: bytes, filename: str) -> str:
    """Extract plain text from uploaded TXT or PDF file."""
    name_lower = filename.lower() if filename else ""
    if name_lower.endswith(".pdf"):
        return _extract_text_from_pdf(content)
    # Default: treat as text (utf-8, with fallbacks)
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return content.decode("latin-1")
        except Exception:
            return content.decode("utf-8", errors="replace")


def _extract_text_from_pdf(content: bytes) -> str:
    """Extract text from PDF bytes."""
    try:
        reader = PdfReader(io.BytesIO(content))
        parts = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                parts.append(text)
        return "\n\n".join(parts).strip() or "(No text extracted from PDF)"
    except Exception as e:
        return f"(Could not extract PDF text: {e})"


def strip_html(html: str) -> str:
    """Simple HTML to plain text: remove tags and decode common entities."""
    if not html:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    text = re.sub(r"</p>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
    return text.strip()


def build_txt_documentation(name: str, description: Optional[str], content: Optional[str], file_note: Optional[str] = None) -> str:
    """Build plain text for a documentation export."""
    lines = [f"# {name}", ""]
    if description:
        lines.append(description)
        lines.append("")
    if content:
        lines.append(strip_html(content))
    elif file_note:
        lines.append(file_note)
    return "\n".join(lines)


def build_txt_activation(name: str, body: str) -> str:
    """Build plain text for an activation template export."""
    cleaned = strip_unfilled_extra_placeholders(strip_html(body))
    return f"# {name}\n\n{cleaned}"


def build_txt_marketing(name: str, subject: str, body: str) -> str:
    """Build plain text for a marketing email template export."""
    return f"# {name}\n\nSubject: {subject}\n\n{strip_html(body)}"


def _escape_pdf_text(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_pdf_bytes(title: str, body_plain: str) -> bytes:
    """Generate PDF bytes from a title and plain text body."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=inch,
        leftMargin=inch,
        topMargin=inch,
        bottomMargin=inch,
    )
    font_name = _unicode_pdf_font_name()
    styles = getSampleStyleSheet()
    heading = ParagraphStyle(
        name="ExportHeading",
        parent=styles["Heading1"],
        fontName=font_name,
        fontSize=16,
        leading=20,
        alignment=TA_LEFT,
    )
    body_style = ParagraphStyle(
        name="ExportBody",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=11,
        leading=14,
        alignment=TA_LEFT,
    )
    story = []
    story.append(Paragraph(_escape_pdf_text(title), heading))
    story.append(Spacer(1, 0.2 * inch))
    blocks = re.split(r"\n{2,}", body_plain or "")
    for block in blocks:
        block = block.strip("\n")
        if not block.strip():
            continue
        story.append(Paragraph(_escape_pdf_text(block).replace("\n", "<br/>"), body_style))
        story.append(Spacer(1, 0.1 * inch))
    doc.build(story)
    buffer.seek(0)
    return buffer.read()
