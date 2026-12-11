"""Turn an uploaded file into (page, text) pairs."""
from __future__ import annotations

import io
from pathlib import PurePath

MAX_BYTES = 10 * 1024 * 1024
ALLOWED = (".pdf", ".txt", ".md")


class IngestError(ValueError):
    """The file cannot be used. The message is safe to show to the user."""


def clean_name(raw: str | None) -> str:
    name = PurePath((raw or "").replace("\\", "/")).name.strip()
    if not name or name.startswith("."):
        raise IngestError("file has no usable name")
    return name[:120]


def read_pages(name: str, data: bytes) -> list[tuple[int, str]]:
    if len(data) > MAX_BYTES:
        raise IngestError(f"{name}: larger than {MAX_BYTES // (1024 * 1024)} MB")
    if not data:
        raise IngestError(f"{name}: file is empty")
    suffix = PurePath(name).suffix.lower()
    if suffix not in ALLOWED:
        raise IngestError(f"{name}: unsupported type (use PDF, TXT or MD)")
    if suffix == ".pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise IngestError(f"{name}: password-protected PDFs are not supported")
            pages = [(i + 1, (p.extract_text() or "").strip()) for i, p in enumerate(reader.pages)]
        except IngestError:
            raise
        except Exception as exc:
            raise IngestError(f"{name}: not a readable PDF") from exc
    else:
        try:
            pages = [(1, data.decode("utf-8").strip())]
        except UnicodeDecodeError as exc:
            raise IngestError(f"{name}: not valid UTF-8 text") from exc
    if not any(t for _, t in pages):
        raise IngestError(f"{name}: no text found (scanned PDFs need OCR, which is not included)")
    return pages
