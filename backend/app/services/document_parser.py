from io import BytesIO
import re
from typing import List

from docx import Document as DocxDocument
from pypdf import PdfReader

_BLANK_LINES_PATTERN = re.compile(r"\n{3,}")
_MAX_PDF_PAGES = 100


class DocumentParsingError(ValueError):
    """Raised when uploaded document text cannot be safely extracted."""


def clean_extracted_text(raw_text: str) -> str:
    """Normalize extracted text without altering factual content."""
    if not raw_text:
        return ""
    text = raw_text.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    normalized = "\n".join(lines).strip()
    return _BLANK_LINES_PATTERN.sub("\n\n", normalized)


def extract_text_from_bytes(content: bytes, file_type: str) -> str:
    """Extract and clean text from PDF, DOCX, TXT, or MD bytes."""
    normalized_type = file_type.lower().lstrip(".")
    if normalized_type == "pdf":
        raw_text = _extract_pdf(content)
    elif normalized_type == "docx":
        raw_text = _extract_docx(content)
    elif normalized_type in {"txt", "md"}:
        raw_text = _extract_plain_text(content)
    else:
        raise DocumentParsingError(f"Unsupported file type for text extraction: {normalized_type}.")

    cleaned = clean_extracted_text(raw_text)
    if not cleaned:
        raise DocumentParsingError(
            "No readable text could be extracted from the uploaded file. "
            "If this is a scanned PDF, upload a text-based PDF or DOCX instead."
        )
    return cleaned


def _extract_pdf(content: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted:
            raise DocumentParsingError("Encrypted PDF files are not supported.")
        if len(reader.pages) > _MAX_PDF_PAGES:
            raise DocumentParsingError(f"PDF exceeds maximum supported page count ({_MAX_PDF_PAGES}).")
        parts: List[str] = []
        for page in reader.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                parts.append(page_text)
        return "\n\n".join(parts)
    except DocumentParsingError:
        raise
    except Exception as exc:
        raise DocumentParsingError("Unable to parse PDF file. Ensure it is a valid, uncorrupted PDF.") from exc


def _extract_docx(content: bytes) -> str:
    try:
        doc = DocxDocument(BytesIO(content))
        parts: List[str] = []
        for paragraph in doc.paragraphs:
            if paragraph.text and paragraph.text.strip():
                parts.append(paragraph.text)
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts)
    except Exception as exc:
        raise DocumentParsingError("Unable to parse DOCX file. Ensure it is a valid Word document.") from exc


def _extract_plain_text(content: bytes) -> str:
    if b"\x00" in content:
        raise DocumentParsingError("File appears to contain binary data instead of plain text.")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentParsingError("Text file must be UTF-8 encoded.") from exc
