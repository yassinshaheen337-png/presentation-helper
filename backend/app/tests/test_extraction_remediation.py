from __future__ import annotations

import pytest

from app.integrations.documents.pdf import TextChunk, _group_chunks_to_lines, extract_page_texts
from app.integrations.documents.segmentation import detect_structure, segment_page_text
from app.integrations.documents.text_processing import (
    extraction_quality,
    normalize_extracted_text,
)
from app.tests.pdf_factory import make_pdf


def _chunk(text: str, x: float, y: float, width: float = 40.0, font_size: float = 12.0) -> TextChunk:
    return TextChunk(
        text=text, x=x, y=y, width=width, height=font_size * 1.2, font_size=font_size
    )


# --------------------------------------------------------------------------- P0-1
def test_segmentation_bullet_lookahead_does_not_crash():
    # A short line followed by a bullet used to call ``str.startswith(compiled_pattern)``
    # and raise TypeError. It must segment normally and must not promote the line to a heading.
    text = "Short standalone title\n- first bullet\n- second bullet\n"
    blocks = segment_page_text(text, page_number=1)
    assert blocks
    assert all(block.block_type != "heading" for block in blocks)
    assert any(block.block_type == "list_item" for block in blocks)


def test_arabic_document_segments_without_crashing():
    text = (
        "الوحدة 1: الخلية النباتية\n"
        "تُدرس فسيولوجيا النبات الوظائف التي تحافظ على حياة النبات.\n"
        "1.1 تركيب الخلية\n"
        "تُحيط بالخلية النباتية جدار خلوي صلب.\n"
        "1.2 جهد الماء\n"
        "ينتقل الماء من المناطق ذات جهد الماء الأعلى إلى الأدنى.\n"
    )
    blocks = segment_page_text(text, page_number=1)
    types = [block.block_type for block in blocks]
    assert "heading" in types
    assert "paragraph" in types
    assert all(block.text for block in blocks if block.block_type != "figure")


# --------------------------------------------------------------------------- P0-2
@pytest.mark.parametrize("flipped_y", [False, True])
def test_pdf_line_order_is_top_to_bottom_for_both_matrix_orientations(tmp_path, flipped_y):
    lines = [
        "First line of the page",
        "Second line of the page",
        "Third line of the page",
        "Page 1",
    ]
    path = tmp_path / ("flipped.pdf" if flipped_y else "normal.pdf")
    path.write_bytes(make_pdf([lines], flipped_y=flipped_y))
    pages = extract_page_texts(path)
    assert len(pages) == 1
    assert pages[0].text.splitlines() == lines


def test_rtl_chunks_assemble_right_to_left():
    chunks = [
        _chunk("النباتية", x=240, y=700, width=50),
        _chunk("الخلية", x=300, y=700, width=45),
        _chunk("Upper line", x=100, y=760, width=80),
    ]
    lines = _group_chunks_to_lines(chunks)
    assert lines[0] == "Upper line"
    assert lines[1] == "الخلية النباتية"


def test_ltr_chunks_assemble_left_to_right():
    chunks = [_chunk("world", x=147, y=700, width=45), _chunk("hello", x=100, y=700, width=40)]
    assert _group_chunks_to_lines(chunks) == ["hello world"]


def test_ligature_chunks_are_rejoined_without_spaces():
    chunks = [
        _chunk("Introduction & Core De", x=80, y=700, width=220),
        _chunk("\ufb01", x=302, y=700, width=10),
        _chunk("nitions", x=315, y=700, width=50),
    ]
    assert _group_chunks_to_lines(chunks) == ["Introduction & Core Definitions"]


# --------------------------------------------------------------------------- P0-3
def test_arabic_presentation_forms_are_normalized_in_logical_order():
    source = "أﺳﺎﺳﻴﺎت ﻓﺴﻴﻮﻟﻮﺟﻴﺎ اﻟﻨﺒﺎت"
    assert normalize_extracted_text(source) == "أساسيات فسيولوجيا النبات"


def test_visual_order_arabic_is_converted_to_logical_order():
    # macOS Quartz emits glyphs in visual order; joining-form evidence proves it.
    assert normalize_extracted_text("ةﺮﺿﺎﺤﻣ") == "محاضرة"


def test_logical_order_arabic_is_never_reversed():
    assert normalize_extracted_text("ﻣﺤﺎﺿﺮة") == "محاضرة"


def test_page_level_visual_override_repairs_low_evidence_chunks():
    # A one-word chunk such as "لودج" has too little joining-form evidence to
    # prove visual order on its own; the page-level decision supplies it.
    assert normalize_extracted_text("لودﺟ", visual=True) == "جدول"


def test_page_level_visual_override_keeps_logical_order_words():
    # Even on a visual-order page, a chunk that proves logical order is kept.
    assert normalize_extracted_text("ﻣﺤﺎﺿﺮة", visual=True) == "محاضرة"


def test_mixed_direction_line_keeps_logical_order_and_punctuation():
    chunks = [
        _chunk("Photographic Sensitometry", x=100, y=700, width=120),
        _chunk("/", x=228, y=700, width=6),
        _chunk("قياس الحساسية الضوئية", x=242, y=700, width=150),
    ]
    lines = _group_chunks_to_lines(chunks)
    assert lines == ["قياس الحساسية الضوئية / Photographic Sensitometry"]


def test_arabic_numbered_heading_punctuation_is_not_split():
    chunks = [
        _chunk("الوحدة", x=506, y=700, width=45, font_size=15),
        _chunk("1", x=497, y=700, width=8, font_size=15),
        _chunk(": الخلية النباتية", x=370, y=700, width=120, font_size=15),
    ]
    assert _group_chunks_to_lines(chunks) == ["الوحدة 1: الخلية النباتية"]


# --------------------------------------------------------------------------- P0-4
def test_quality_flags_control_and_private_use_characters():
    text = "علم قياس \uf000 الحساسية \x01 الضوئية"
    quality = extraction_quality(text * 4)
    assert quality.is_corrupt is True
    assert quality.control_chars > 0
    assert quality.private_use_chars > 0
    assert quality.confidence_penalty > 0.0
    assert quality.reasons


def test_quality_flags_shattered_arabic_glyph_runs():
    # Representative of the real Quartz Arabic book, where letters arrive one per chunk.
    text = "ا ل ت ع ر ض إ ل ى ا ل ك ث ا ف ة"
    quality = extraction_quality(text)
    assert quality.is_corrupt is True
    assert quality.single_char_token_ratio > 0.25


def test_quality_accepts_healthy_arabic_text():
    quality = extraction_quality("تُدرس فسيولوجيا النبات الوظائف التي تحافظ على حياة النبات.")
    assert quality.is_corrupt is False
    assert quality.confidence_penalty == 0.0
    assert quality.presentation_ratio == 0.0


# --------------------------------------------------------------------------- P1
def test_footer_is_not_promoted_to_a_chapter():
    pages = [
        (1, "Chapter 1 Cells\nBody text."),
        (2, "1.1 Membrane\nBody text."),
        (3, "Page 3"),
    ]
    chapters = detect_structure(pages)
    titles = [chapter["title"] for chapter in chapters]
    assert titles == ["Chapter 1 Cells"]
    assert all("Page" not in title for title in titles)


def test_arabic_footer_is_not_promoted_to_a_chapter():
    pages = [(1, "الوحدة 1: الخلية\nنص."), (2, "صفحة 2")]
    chapters = detect_structure(pages)
    assert len(chapters) == 1
    assert chapters[0]["title"] == "الوحدة 1: الخلية"


def test_numbered_list_items_are_not_promoted_to_lessons():
    pages = [
        (1, "Chapter 1 Respiration\nBody text."),
        (
            2,
            "1. Stage one invests two ATP molecules to activate glucose.\n"
            "2. Stage two produces four ATP molecules and two NADH molecules.",
        ),
    ]
    chapters = detect_structure(pages)
    assert len(chapters) == 1
    assert chapters[0]["title"] == "Chapter 1 Respiration"
    assert chapters[0]["lessons"] == []


def test_table_rows_are_not_promoted_to_lessons():
    pages = [
        (1, "Chapter 1 Data\nBody text."),
        (2, "5 1.2 1.11 0.29\n4 0.9 0.82 0.35\n3 0.6 0.47 0.28"),
    ]
    chapters = detect_structure(pages)
    assert len(chapters) == 1
    assert chapters[0]["lessons"] == []


def test_corrupt_glyph_lines_do_not_become_headings():
    pages = [(1, "Chapter 1 Cells\nBody."), (2, "5 c c c\nا ل خ ل ي ة")]
    chapters = detect_structure(pages)
    assert [chapter["title"] for chapter in chapters] == ["Chapter 1 Cells"]


def test_table_lines_become_a_single_table_block():
    text = (
        "1.2 A Comparison of Speed Standards\n"
        "Standard   Scale type   Formula   Equivalent\n"
        "ISO   Arithmetic   S = 0.8 / Hm   ISO 100/21\n"
        "DIN   Logarithmic   +3 degrees doubles speed   21 DIN\n"
    )
    blocks = segment_page_text(text, page_number=3)
    tables = [block for block in blocks if block.block_type == "table"]
    assert len(tables) == 1
    assert "ISO" in tables[0].text
    assert "DIN" in tables[0].text
    assert tables[0].needs_review is True


def test_footer_line_is_not_a_heading_block():
    text = "Chapter 1 Cells\nA body sentence that ends the page.\nPage 4\n"
    blocks = segment_page_text(text, page_number=4)
    assert all(
        block.block_type != "heading" for block in blocks if block.text.strip() == "Page 4"
    )
