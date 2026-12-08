"""Unit tests for services/document_extractor.py.

The plain-text path is dependency-free and always tested; rich-format paths
are exercised only when markitdown is installed (docs extra).
"""

import pytest

from eq_chatbot_core.services.document_extractor import (
    MAX_DOC_BYTES,
    ExtractionResult,
    extract_markdown,
    is_document_extraction_available,
    supported_extensions,
)


class TestPlainTextExtraction:
    def test_markdown_passthrough(self):
        result = extract_markdown(b"# Title\n\nBody text.", "notes.md")
        assert isinstance(result, ExtractionResult)
        assert result.markdown == "# Title\n\nBody text."
        assert result.images == []
        assert result.warnings == []

    def test_txt_passthrough(self):
        result = extract_markdown("Umlaute: äöüß".encode(), "notes.txt")
        assert "äöüß" in result.markdown

    def test_latin1_fallback_warns(self):
        result = extract_markdown("Größe".encode("latin-1"), "legacy.txt")
        assert result.markdown
        assert any("Latin-1" in w for w in result.warnings)


class TestGuards:
    def test_too_large_rejected(self):
        with pytest.raises(ValueError, match="too large"):
            extract_markdown(b"x", "a.md", max_bytes=0)

    def test_default_limit_constant(self):
        assert MAX_DOC_BYTES == 50 * 1024 * 1024

    def test_unsupported_extension_rejected(self):
        with pytest.raises(ValueError, match="Unsupported"):
            extract_markdown(b"data", "malware.exe")

    def test_non_bytes_rejected(self):
        with pytest.raises(ValueError, match="bytes"):
            extract_markdown("not bytes", "a.md")

    def test_supported_extensions_always_include_plain_text(self):
        exts = supported_extensions()
        assert ".md" in exts
        assert ".txt" in exts


class TestRichFormats:
    def test_missing_markitdown_yields_warning_not_crash(self, monkeypatch):
        import eq_chatbot_core.services.document_extractor as mod

        monkeypatch.setattr(mod, "_markitdown_available", False)
        result = extract_markdown(b"%PDF-1.4 fake", "doc.pdf")
        assert result.markdown == ""
        assert any("markitdown" in w for w in result.warnings)

    @pytest.mark.skipif(
        not is_document_extraction_available(),
        reason="markitdown not installed (docs extra)",
    )
    def test_html_extraction(self):
        html = b"<html><body><h1>Hello</h1><p>World</p></body></html>"
        result = extract_markdown(html, "page.html")
        assert "Hello" in result.markdown
        assert "World" in result.markdown


def _pymupdf_available() -> bool:
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return False
    return True


def _form_pdf(pages: list[list[dict]]) -> bytes:
    """Build a fillable PDF: each item is a label text plus a widget below it.

    Item keys: ``label`` (text drawn above the field, may be ""), ``name``,
    ``value``, ``kind`` ("text" default, "checkbox", "combo"), ``tooltip``,
    ``choices`` (combo only).
    """
    import pymupdf

    doc = pymupdf.open()
    for items in pages:
        page = doc.new_page()
        y = 72
        for item in items:
            if item.get("label"):
                page.insert_text((72, y), item["label"], fontsize=10)
            rect = pymupdf.Rect(72, y + 6, 520, y + 46)
            widget = pymupdf.Widget()
            widget.field_name = item["name"]
            widget.rect = rect
            if item.get("tooltip"):
                widget.field_label = item["tooltip"]
            kind = item.get("kind", "text")
            if kind == "checkbox":
                widget.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
                widget.rect = pymupdf.Rect(72, y + 6, 86, y + 20)
                widget.field_value = bool(item.get("value"))
            elif kind == "combo":
                widget.field_type = pymupdf.PDF_WIDGET_TYPE_COMBOBOX
                widget.choice_values = item["choices"]
                widget.field_value = item.get("value") or ""
            else:
                widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
                widget.field_flags = pymupdf.PDF_TX_FIELD_IS_MULTILINE
                widget.field_value = item.get("value") or ""
            page.add_widget(widget)
            y += 80
    return doc.tobytes()


@pytest.mark.skipif(not _pymupdf_available(), reason="PyMuPDF not installed (docs extra)")
class TestPdfFormFields:
    """Answers typed into PDF form fields live in widget annotations, not in
    the page text — markitdown/pdfminer never sees them."""

    def test_filled_text_fields_follow_their_question(self):
        pdf = _form_pdf(
            [
                [
                    {"label": "1. Which coating lines do we run?", "name": "Q_F01", "value": "Line A, 1,900 mm"},
                    {"label": "2. Usable width after edges?", "name": "Q_F02", "value": "about 1,850 mm"},
                ]
            ]
        )
        result = extract_markdown(pdf, "questionnaire.pdf")
        md = result.markdown
        assert "## Filled-in form fields" in md
        assert "### 1. Which coating lines do we run?" in md
        assert "Line A, 1,900 mm" in md
        # answer sits below its own question, before the next one
        assert md.index("### 1. Which") < md.index("Line A") < md.index("### 2. Usable") < md.index("about 1,850")

    def test_multiline_value_is_kept_whole(self):
        long_answer = "First line\nSecond line\n" + "x" * 2000
        pdf = _form_pdf([[{"label": "3. Long answer?", "name": "F03", "value": long_answer}]])
        result = extract_markdown(pdf, "q.pdf")
        assert "Second line" in result.markdown
        assert "x" * 2000 in result.markdown

    def test_empty_fields_are_skipped(self):
        pdf = _form_pdf(
            [
                [
                    {"label": "4. Answered?", "name": "F04", "value": "yes"},
                    {"label": "5. Left blank?", "name": "F05", "value": ""},
                ]
            ]
        )
        md = extract_markdown(pdf, "q.pdf").markdown
        assert "### 4. Answered?" in md
        assert "### 5. Left blank?" not in md

    def test_pdf_without_filled_fields_is_unchanged(self):
        pdf = _form_pdf([[{"label": "6. Nobody answered", "name": "F06", "value": ""}]])
        md = extract_markdown(pdf, "q.pdf").markdown
        assert "Filled-in form fields" not in md

    def test_fields_across_pages_keep_document_order(self):
        pdf = _form_pdf(
            [
                [{"label": "7. On page one", "name": "F07", "value": "answer one"}],
                [{"label": "8. On page two", "name": "F08", "value": "answer two"}],
            ]
        )
        md = extract_markdown(pdf, "q.pdf").markdown
        assert md.index("answer one") < md.index("### 8. On page two") < md.index("answer two")

    def test_field_without_text_above_falls_back_to_tooltip_then_name(self):
        pdf = _form_pdf(
            [
                [
                    {"label": "", "name": "contact_phone", "tooltip": "Phone number", "value": "+49 0000"},
                    {"label": "", "name": "internal_ref", "value": "R-17"},
                ]
            ]
        )
        md = extract_markdown(pdf, "q.pdf").markdown
        assert "### Phone number" in md
        assert "### internal_ref" in md

    def test_checkbox_and_combo_values(self):
        pdf = _form_pdf(
            [
                [
                    {"label": "9. RoHS compliant", "name": "F09", "kind": "checkbox", "value": True},
                    {"label": "10. Not ticked", "name": "F10", "kind": "checkbox", "value": False},
                    {
                        "label": "11. Unit",
                        "name": "F11",
                        "kind": "combo",
                        "choices": ["mm", "inch"],
                        "value": "mm",
                    },
                ]
            ]
        )
        md = extract_markdown(pdf, "q.pdf").markdown
        assert "### 9. RoHS compliant\n\n[x]" in md
        assert "10. Not ticked" not in md.split("## Filled-in form fields")[1]
        assert "### 11. Unit\n\nmm" in md

    def test_form_answers_survive_without_markitdown(self, monkeypatch):
        import eq_chatbot_core.services.document_extractor as mod

        monkeypatch.setattr(mod, "_markitdown_available", False)
        pdf = _form_pdf([[{"label": "12. Only in the field", "name": "F12", "value": "kept"}]])
        result = extract_markdown(pdf, "q.pdf")
        assert "kept" in result.markdown
        assert any("markitdown" in w for w in result.warnings)

    def test_field_limit_is_enforced(self, monkeypatch):
        import eq_chatbot_core.services.document_extractor as mod

        monkeypatch.setattr(mod, "MAX_FORM_FIELDS", 1)
        pdf = _form_pdf(
            [
                [
                    {"label": "13. First", "name": "F13", "value": "a"},
                    {"label": "14. Second", "name": "F14", "value": "b"},
                ]
            ]
        )
        result = extract_markdown(pdf, "q.pdf")
        assert "### 13. First" in result.markdown
        assert "### 14. Second" not in result.markdown
        assert any("form field limit" in w.lower() for w in result.warnings)

    def test_radio_group_reports_question_and_chosen_option(self):
        md = extract_markdown(_radio_pdf("Water"), "q.pdf").markdown
        assert "### Coating type?\n\nWater-based" in md
        assert "Solvent\n" not in md.split("## Filled-in form fields")[1]

    def test_unselected_radio_group_adds_nothing(self):
        md = extract_markdown(_radio_pdf("Off"), "q.pdf").markdown
        assert "Filled-in form fields" not in md

    def test_xfa_form_without_widget_values_warns(self):
        result = extract_markdown(_radio_pdf("Off", xfa=True), "q.pdf")
        assert any("XFA" in w for w in result.warnings)

    def test_password_fields_are_never_extracted(self):
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Password", fontsize=10)
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = "pw"
        widget.rect = pymupdf.Rect(72, 78, 300, 98)
        widget.field_flags = pymupdf.PDF_TX_FIELD_IS_PASSWORD
        widget.field_value = "s3cret-value"
        page.add_widget(widget)
        md = extract_markdown(doc.tobytes(), "q.pdf").markdown
        assert "s3cret-value" not in md

    def test_equal_names_with_different_values_are_all_kept(self):
        pdf = _form_pdf(
            [
                [{"label": "Name", "name": "name", "value": "first respondent"}],
                [{"label": "Name", "name": "name2", "value": "second respondent"}],
            ]
        )
        md = extract_markdown(pdf, "merged.pdf").markdown
        assert "first respondent" in md
        assert "second respondent" in md

    def test_answer_cannot_open_its_own_heading(self):
        pdf = _form_pdf([[{"label": "15. Notes", "name": "F15", "value": "## Not a heading\nplain"}]])
        md = extract_markdown(pdf, "q.pdf").markdown
        assert "\n## Not a heading" not in md
        assert "\\## Not a heading" in md

    def test_label_left_of_field_beats_line_above(self):
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 60), "Section A: Contact", fontsize=10)
        page.insert_text((72, 90), "City:", fontsize=10)
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = "city"
        widget.rect = pymupdf.Rect(110, 78, 400, 96)
        widget.field_value = "Example Town"
        page.add_widget(widget)
        md = extract_markdown(doc.tobytes(), "q.pdf").markdown
        assert "### City:\n\nExample Town" in md

    def test_heading_and_intro_in_the_same_text_block_stay_out_of_the_label(self):
        """Section heading, intro paragraph and a two-sentence question set
        tight together: only the question is the label."""
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 60), "B. Order intake", fontsize=14)
        page.insert_text((72, 75), "Orders are checked by sales first.", fontsize=9.5)
        page.insert_text((72, 87), "7. Which details must be present? Name", fontsize=9.5)
        page.insert_text((72, 99), "them all, including the delivery address.", fontsize=9.5)
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = "F07"
        widget.rect = pymupdf.Rect(72, 106, 520, 150)
        widget.field_value = "article, quantity, date"
        page.add_widget(widget)
        md = extract_markdown(doc.tobytes(), "q.pdf").markdown
        assert (
            "### 7. Which details must be present? Name them all, including the delivery address.\n\n"
            "article, quantity, date"
        ) in md


def _radio_pdf(selected: str, xfa: bool = False) -> bytes:
    """Hand-built PDF with one radio group ("Solvent" / "Water"), as form
    tools write it — PyMuPDF itself cannot create radio groups."""
    xfa_entry = " /XFA (<xdp:xdp/>)" if xfa else ""
    objs = {
        1: f"<< /Type /Catalog /Pages 2 0 R /AcroForm << /Fields [5 0 R]{xfa_entry} >> >>",
        2: "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Annots [6 0 R 7 0 R]"
        " /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>",
        5: f"<< /FT /Btn /Ff 49152 /T (coat) /V /{selected} /Kids [6 0 R 7 0 R] >>",
        6: f"<< /Type /Annot /Subtype /Widget /Parent 5 0 R /Rect [72 690 86 704]"
        f" /AS /{'Solvent' if selected == 'Solvent' else 'Off'} /AP << /N << /Solvent 8 0 R /Off 8 0 R >> >> >>",
        7: f"<< /Type /Annot /Subtype /Widget /Parent 5 0 R /Rect [72 660 86 674]"
        f" /AS /{'Water' if selected == 'Water' else 'Off'} /AP << /N << /Water 8 0 R /Off 8 0 R >> >> >>",
    }
    text = (
        b"BT /F1 10 Tf 72 720 Td (Coating type?) Tj ET "
        b"BT /F1 10 Tf 100 693 Td (Solvent) Tj ET "
        b"BT /F1 10 Tf 100 663 Td (Water-based) Tj ET"
    )
    out = b"%PDF-1.7\n"
    offsets = {}
    for n in range(1, 9):
        offsets[n] = len(out)
        if n == 4:
            body = b"<< /Length %d >>\nstream\n" % len(text) + text + b"\nendstream"
        elif n == 8:
            body = b"<< /BBox [0 0 14 14] /Length 0 >>\nstream\n\nendstream"
        else:
            body = objs[n].encode()
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 9\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % offsets[n] for n in range(1, 9))
    out += b"trailer << /Size 9 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
    return out
