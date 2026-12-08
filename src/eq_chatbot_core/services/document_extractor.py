"""Document-to-Markdown extraction for knowledge ingestion.

This module converts uploaded office documents (PDF, DOCX, PPTX, XLSX, ODT,
Markdown, plain text) into Markdown so downstream consumers (e.g. the Odoo
``eq_knowledge_ai`` module) can feed them through an LLM restructuring step
and store them as knowledge-base articles.

Requires the 'docs' extra for rich formats: pip install eq-chatbot-core[docs]
Plain ``.md``/``.txt`` extraction works without any optional dependency.

Design notes (mirrors utils/pdf.py):

* optional imports are guarded — :func:`is_document_extraction_available`
  reports whether rich formats work, nothing raises at import time,
* hard resource limits bound memory/CPU when processing untrusted uploads,
* embedded images are returned as raw blobs so the caller decides where to
  store them (Odoo creates ``ir.attachment`` records and rewrites links).
"""

import io
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any

_logger = logging.getLogger(__name__)

# Track optional-dependency availability (resolved lazily, cached).
_markitdown_available: bool | None = None
_pymupdf_available: bool | None = None

# Resource limits to bound memory/CPU when processing untrusted documents.
MAX_DOC_BYTES = 50 * 1024 * 1024  # 50 MB raw input
MAX_IMAGES = 50  # never extract more embedded images than this
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # skip embedded images larger than 10 MB
MAX_FORM_FIELDS = 1000  # never read more filled-in PDF form fields than this
MAX_FORM_WIDGETS = 20_000  # never inspect more widgets (filled or not) than this
MAX_FORM_VALUE_CHARS = 20_000  # cut a single form-field answer beyond this length
MAX_FORM_TOTAL_CHARS = 500_000  # stop adding form-field answers beyond this total
_FORM_LABEL_MAX_CHARS = 300  # cut a label (question text, tooltip, name) beyond this
# A text block counts as a field's label when it ends at most this far (in PDF
# points) above the field. Questionnaires put the question 4-8 pt above it.
_FORM_LABEL_MAX_GAP = 60.0
# ... or when it sits on the field's line at most this far to its left/right.
_FORM_LABEL_MAX_SIDE_GAP = 200.0
# A label this close to the left of a text field is its label ("Name: [   ]").
_FORM_LABEL_TIGHT_GAP = 30.0
_FORM_SECTION_HEADING = "## Filled-in form fields"
# On-state names that only mean "ticked" and carry no option text of their own.
_GENERIC_ON_STATES = {"yes", "on", "1", "true", "ja", "oui", "si", "sí", "x"}
_ANNOT_FLAG_HIDDEN = 2
_ANNOT_FLAG_NOVIEW = 32
# (x0, y0, x1, y1, text, font size) of one text line on a page
_TextBox = tuple[float, float, float, float, str, float]
# Lines of one label sit this close; a wider gap starts another paragraph.
_FORM_LABEL_LINE_GAP = 4.0
_NUMBERED_QUESTION = re.compile(r"^\s*(\d{1,3}|[A-Za-z])[.)]\s")

# Formats extractable without optional dependencies.
PLAIN_TEXT_EXTENSIONS = {".md", ".markdown", ".txt"}
# Formats handled by markitdown (requires the 'docs' extra).
MARKITDOWN_EXTENSIONS = {".pdf", ".docx", ".pptx", ".xlsx", ".html", ".htm", ".csv"}
SUPPORTED_EXTENSIONS = PLAIN_TEXT_EXTENSIONS | MARKITDOWN_EXTENSIONS

_IMAGE_MIME_BY_EXT = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
}


@dataclass
class ExtractionResult:
    """Result of a document-to-Markdown extraction.

    Attributes:
        markdown: Extracted Markdown text ("" if nothing could be extracted).
        images: Embedded images as ``(bytes, mimetype)`` tuples (PDF only for
            now; other rich formats return an empty list plus a warning).
        warnings: Human-readable, non-fatal issues encountered on the way.
    """

    markdown: str = ""
    images: list[tuple[bytes, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def is_document_extraction_available() -> bool:
    """Check whether rich-format extraction is available (markitdown installed).

    Plain ``.md``/``.txt`` extraction always works; this flag only gates
    PDF/DOCX/PPTX/XLSX/ODT/HTML/CSV support.

    Returns:
        bool: True if markitdown is installed and importable.
    """
    global _markitdown_available
    if _markitdown_available is None:
        try:
            import markitdown  # noqa: F401

            _markitdown_available = True
            _logger.debug("markitdown is available for document extraction")
        except ImportError:
            _markitdown_available = False
            _logger.warning(
                "markitdown not installed. Rich document extraction unavailable. "
                "Install with: pip install eq-chatbot-core[docs]"
            )
    return _markitdown_available


def _is_pymupdf_available() -> bool:
    """PyMuPDF availability (used for embedded-image extraction from PDFs)."""
    global _pymupdf_available
    if _pymupdf_available is None:
        try:
            import pymupdf  # noqa: F401

            _pymupdf_available = True
        except ImportError:
            _pymupdf_available = False
    return _pymupdf_available


def supported_extensions() -> set[str]:
    """Extensions the extractor can currently handle (given installed extras)."""
    if is_document_extraction_available():
        return set(SUPPORTED_EXTENSIONS)
    return set(PLAIN_TEXT_EXTENSIONS)


def extract_markdown(file_bytes: bytes, filename: str, max_bytes: int = MAX_DOC_BYTES) -> ExtractionResult:
    """Convert an uploaded document into Markdown.

    Args:
        file_bytes: Raw document bytes.
        filename: Original filename — the extension selects the extraction path.
        max_bytes: Reject inputs larger than this (DoS guard).

    Returns:
        ExtractionResult: Markdown + embedded images + warnings. On failure the
        markdown is "" and the reason lands in ``warnings`` (callers surface it
        to the user); only invalid *arguments* raise.

    Raises:
        ValueError: If ``file_bytes`` exceeds ``max_bytes`` or the extension is
            unsupported — programmer/caller errors, not content problems.
    """
    if not isinstance(file_bytes, (bytes, bytearray)):
        raise ValueError("file_bytes must be bytes")
    if len(file_bytes) > max_bytes:
        raise ValueError(f"Document too large: {len(file_bytes)} bytes (max {max_bytes})")
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported document type: '{ext or filename}'")

    if ext in PLAIN_TEXT_EXTENSIONS:
        return _extract_plain_text(bytes(file_bytes))

    result = _extract_with_markitdown(bytes(file_bytes), ext)
    if ext == ".pdf":
        # Answers typed into form fields live in widget annotations, which
        # markitdown (pdfminer) does not read — only the page text.
        _append_pdf_form_fields(bytes(file_bytes), result)
        _append_pdf_images(bytes(file_bytes), result)
    elif result.markdown:
        result.warnings.append(f"Embedded images are not extracted from {ext} files yet.")
    return result


def _extract_plain_text(file_bytes: bytes) -> ExtractionResult:
    """Markdown/plain-text passthrough (dependency-free)."""
    try:
        return ExtractionResult(markdown=file_bytes.decode("utf-8"))
    except UnicodeDecodeError:
        try:
            return ExtractionResult(
                markdown=file_bytes.decode("latin-1"),
                warnings=["File was not valid UTF-8; decoded as Latin-1."],
            )
        except Exception:  # pragma: no cover - latin-1 decodes any byte string
            return ExtractionResult(warnings=["Could not decode text file."])


def _extract_with_markitdown(file_bytes: bytes, ext: str) -> ExtractionResult:
    """Rich-format extraction via markitdown (requires the 'docs' extra)."""
    if not is_document_extraction_available():
        return ExtractionResult(
            warnings=[
                "markitdown is not installed — rich document extraction is unavailable. Install eq-chatbot-core[docs]."
            ]
        )
    try:
        from markitdown import MarkItDown

        converter = MarkItDown(enable_plugins=False)
        try:
            # markitdown >= 0.1.x routes format detection through StreamInfo.
            from markitdown import StreamInfo

            converted = converter.convert_stream(io.BytesIO(file_bytes), stream_info=StreamInfo(extension=ext))
        except ImportError:
            # Older releases accept the extension as a keyword argument.
            converted = converter.convert_stream(io.BytesIO(file_bytes), file_extension=ext)
        markdown = (getattr(converted, "text_content", "") or "").strip()
        if not markdown:
            return ExtractionResult(warnings=["The document contained no extractable text."])
        return ExtractionResult(markdown=markdown)
    except Exception as err:  # noqa: BLE001 - any converter failure is a content problem
        _logger.warning("document extraction failed for %s: %s", ext, err)
        return ExtractionResult(warnings=[f"Extraction failed: {err}"])


def _append_pdf_form_fields(file_bytes: bytes, result: ExtractionResult) -> None:
    """Append the answers typed into a PDF's form fields (best effort, capped).

    Every filled field becomes a ``### <label>`` heading followed by its value,
    in page and reading order. The label is the text block right above the
    field (where questionnaires print the question), else a block on the same
    line, else the field's tooltip, else its technical name. For a ticked
    checkbox or radio button the option text beside it becomes the value.
    Empty, unticked, hidden and password fields are left out, so a blank form
    adds nothing.
    """
    if not _is_pymupdf_available():
        if result.markdown:
            result.warnings.append("PyMuPDF not installed — PDF form-field values were not extracted.")
        return
    entries: list[tuple[str, str]] = []
    try:
        import pymupdf

        with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
            if doc.needs_pass:
                return
            has_xfa = _pdf_has_xfa(doc)
            if doc.is_form_pdf:
                entries = _collect_form_entries(doc, pymupdf, result)
            if has_xfa and not entries:
                result.warnings.append(
                    "This PDF is an XFA form; values stored only in its XFA data were not extracted."
                )
    except Exception as err:  # noqa: BLE001 - form-field extraction is best effort
        _logger.warning("PDF form-field extraction failed: %s", err)
        result.warnings.append(f"PDF form-field values could not be extracted: {err}")
    if not entries:
        return
    section = "\n\n".join([_FORM_SECTION_HEADING] + [f"### {label}\n\n{value}" for label, value in entries])
    if not result.markdown:
        # A form whose text came only from its fields: the earlier "no text"
        # verdict no longer holds.
        result.warnings = [w for w in result.warnings if "no extractable text" not in w]
    result.markdown = f"{result.markdown}\n\n{section}".strip()


def _pdf_has_xfa(doc: Any) -> bool:
    try:
        return bool(doc.xref_get_key(doc.pdf_catalog(), "AcroForm/XFA")[0] != "null")
    except Exception:  # noqa: BLE001 - a broken catalog simply means "no XFA"
        return False


def _collect_form_entries(doc: Any, pymupdf: Any, result: ExtractionResult) -> list[tuple[str, str]]:
    """Walk all widgets in reading order and return ``(label, value)`` pairs."""
    entries: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    inspected = 0
    total_chars = 0
    for page in doc:
        if page.first_widget is None:
            continue  # no get_text() on pages without fields
        widgets = []
        for widget in page.widgets():
            inspected += 1
            if inspected > MAX_FORM_WIDGETS:
                result.warnings.append(f"Form widget limit reached ({MAX_FORM_WIDGETS}); remaining fields skipped.")
                return entries
            widgets.append(widget)
        widgets.sort(key=lambda w: (round(w.rect.y0), w.rect.x0))
        lines = _page_lines(page, [w.rect for w in widgets])
        for widget in widgets:
            try:
                entry = _form_entry(doc, widget, lines, pymupdf)
            except Exception as err:  # noqa: BLE001 - one broken widget must not cost the others
                _logger.debug("skipping unreadable form widget: %s", err)
                continue
            if entry is None:
                continue
            # The same field shown twice (one field, several widgets) carries
            # the same value; equal names with different values are kept.
            key = (widget.field_name or "", entry[1])
            if key in seen:
                continue
            if len(entries) >= MAX_FORM_FIELDS:
                result.warnings.append(f"Form field limit reached ({MAX_FORM_FIELDS}); remaining form fields skipped.")
                return entries
            total_chars += len(entry[0]) + len(entry[1])
            if total_chars > MAX_FORM_TOTAL_CHARS:
                result.warnings.append(
                    f"Form text limit reached ({MAX_FORM_TOTAL_CHARS} characters); remaining form fields skipped."
                )
                return entries
            seen.add(key)
            if entries and entries[-1][0] == entry[0]:
                # several ticked options under one question: one heading
                entries[-1] = (entry[0], f"{entries[-1][1]}\n\n{entry[1]}")
            else:
                entries.append(entry)
    return entries


def _form_entry(doc: Any, widget: Any, lines: list[_TextBox], pymupdf: Any) -> tuple[str, str] | None:
    """``(label, value)`` for one widget, or None when it holds nothing to report."""
    kind = widget.field_type
    if kind in (pymupdf.PDF_WIDGET_TYPE_BUTTON, pymupdf.PDF_WIDGET_TYPE_SIGNATURE):
        return None
    if _widget_is_hidden(doc, widget):
        return None
    if kind == pymupdf.PDF_WIDGET_TYPE_TEXT and (widget.field_flags or 0) & pymupdf.PDF_TX_FIELD_IS_PASSWORD:
        return None
    above, beside = _form_label_candidates(widget, lines)
    fallback = widget.field_label or widget.field_name or "Field"
    if kind in (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON):
        state = _ticked_state(widget)
        if state is None:
            return None
        if above and beside:
            return _clean_label(above), _escape_md(_clean_label(beside))
        return _clean_label(beside or above or fallback), state
    value = _text_value(widget.field_value)
    if not value:
        return None
    # "Name: [   ]" — a label right before the field on its own line beats a
    # line further up (a section heading, the previous field's label).
    tight_left = _tight_left_label(widget, lines)
    return _clean_label(tight_left or above or beside or fallback), value


def _tight_left_label(widget: Any, lines: list[_TextBox]) -> str:
    rect = widget.rect
    left = [
        b
        for b in lines
        if b[1] < rect.y1 and b[3] > rect.y0 and b[2] <= rect.x0 + 2 and rect.x0 - b[2] <= _FORM_LABEL_TIGHT_GAP
    ]
    return str(max(left, key=lambda b: b[2])[4]) if left else ""


def _widget_is_hidden(doc: Any, widget: Any) -> bool:
    try:
        kind, raw = doc.xref_get_key(widget.xref, "F")
        flags = int(raw) if kind == "int" else 0
    except Exception:  # noqa: BLE001 - unreadable flags: treat as visible
        return False
    return bool(flags & (_ANNOT_FLAG_HIDDEN | _ANNOT_FLAG_NOVIEW))


def _ticked_state(widget: Any) -> str | None:
    """For a checkbox/radio widget: None when unticked, else what to report.

    Only this widget's own on-state counts — a group shares one field value,
    but PyMuPDF reports "Off" for every option that is not the chosen one.
    """
    raw = widget.field_value
    if raw is True:
        return "[x]"
    if raw in (None, False, "") or str(raw).strip().lstrip("/").lower() == "off":
        return None
    on_state = widget.on_state()
    if on_state not in (None, True, False, "") and str(raw) != str(on_state):
        return None
    name = str(raw).strip().lstrip("/")
    return "[x]" if name.lower() in _GENERIC_ON_STATES else _escape_md(name)


def _text_value(raw: Any) -> str:
    if isinstance(raw, (list, tuple)):
        text = ", ".join(str(item) for item in raw if item)
    else:
        text = "" if raw is None else str(raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) > MAX_FORM_VALUE_CHARS:
        text = text[:MAX_FORM_VALUE_CHARS] + " …"
    return _escape_md(text)


def _escape_md(text: str) -> str:
    """Keep an answer from opening a heading of its own inside the section."""
    return "\n".join("\\" + line if line.lstrip().startswith("#") else line for line in text.split("\n"))


def _clean_label(text: str) -> str:
    label = " ".join(str(text).split()) or "Field"
    if len(label) > _FORM_LABEL_MAX_CHARS:
        label = label[:_FORM_LABEL_MAX_CHARS] + " …"
    return label.lstrip("#").strip() or "Field"


def _page_lines(page: Any, widget_rects: list[Any]) -> list[_TextBox]:
    """Text lines of a page, without the text shown inside fields.

    PyMuPDF counts a field's displayed value as page text; a line whose centre
    lies inside a widget is that value, not a label, and is dropped.
    """
    lines: list[_TextBox] = []
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(span.get("text", "") for span in spans).strip()
            if not text:
                continue
            x0, y0, x1, y1 = line["bbox"]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            if any(r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1 for r in widget_rects):
                continue
            size = max((float(span.get("size", 0)) for span in spans), default=0.0)
            lines.append((x0, y0, x1, y1, text, size))
    return lines


def _label_above(rect: Any, lines: list[_TextBox]) -> str:
    """The paragraph that ends right above the field — the question.

    Collects the nearest line above and every line that sits tight above it
    in the same font size. If one of them starts a numbered question
    ("7. ..."), the label starts there; otherwise it starts after the last line
    ending a sentence. A section heading (other size) or an intro paragraph in
    the same text block thus stays out, while a question of two sentences
    stays whole.
    """
    candidates = [
        b
        for b in lines
        if b[3] <= rect.y0 + 2 and rect.y0 - b[3] <= _FORM_LABEL_MAX_GAP and b[2] > rect.x0 and b[0] < rect.x1
    ]
    if not candidates:
        return ""
    picked = [max(candidates, key=lambda b: b[3])]  # bottom-up
    while len(picked) < 20:
        top = picked[-1]
        above = [
            b
            for b in lines
            if b[1] < top[1] - 1
            and b[3] <= top[1] + 3  # line boxes of tight text may overlap a little
            and top[1] - b[3] <= _FORM_LABEL_LINE_GAP
            and b[2] > top[0]
            and b[0] < top[2]
            and abs(b[5] - top[5]) <= 0.6
        ]
        if not above:
            break
        picked.append(max(above, key=lambda b: b[3]))
    numbered = [i for i, b in enumerate(picked) if _NUMBERED_QUESTION.match(b[4])]
    if numbered:
        picked = picked[: numbered[0] + 1]
    else:
        for i, b in enumerate(picked[1:], start=1):
            if b[4].rstrip().endswith((".", "?", "!", ":")):
                picked = picked[:i]
                break
    return " ".join(b[4] for b in reversed(picked))


def _form_label_candidates(widget: Any, lines: list[_TextBox]) -> tuple[str, str]:
    """Question above the widget and nearest line beside it ("" if none)."""
    rect = widget.rect

    def side_gap(b: _TextBox) -> float:
        return float(rect.x0 - b[2]) if b[2] <= rect.x0 + 2 else float(b[0] - rect.x1)

    beside = [
        b
        for b in lines
        if b[1] < rect.y1
        and b[3] > rect.y0
        and (b[2] <= rect.x0 + 2 or b[0] >= rect.x1 - 2)
        and side_gap(b) <= _FORM_LABEL_MAX_SIDE_GAP
    ]
    beside_text = str(min(beside, key=side_gap)[4]) if beside else ""
    return _label_above(rect, lines), beside_text


def _append_pdf_images(file_bytes: bytes, result: ExtractionResult) -> None:
    """Collect embedded images from a PDF (best effort, capped)."""
    if not result.markdown:
        return
    if not _is_pymupdf_available():
        result.warnings.append("PyMuPDF not installed — embedded PDF images were not extracted.")
        return
    try:
        import pymupdf

        with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
            seen_xrefs = set()
            for page in doc:
                for image_info in page.get_images(full=True):
                    xref = image_info[0]
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    if len(result.images) >= MAX_IMAGES:
                        result.warnings.append(f"Image limit reached ({MAX_IMAGES}); remaining images skipped.")
                        return
                    extracted = doc.extract_image(xref)
                    blob = extracted.get("image") or b""
                    if not blob or len(blob) > MAX_IMAGE_BYTES:
                        continue
                    mimetype = _IMAGE_MIME_BY_EXT.get((extracted.get("ext") or "").lower())
                    if mimetype:
                        result.images.append((blob, mimetype))
    except Exception as err:  # noqa: BLE001 - image extraction is best effort
        _logger.warning("PDF image extraction failed: %s", err)
        result.warnings.append(f"Embedded PDF images could not be extracted: {err}")
