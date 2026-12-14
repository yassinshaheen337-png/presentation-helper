"""Gate 5.5 regressions: page geometry, layout roles, columns, tables, bidi.

Synthetic fixtures use real PDFs where the PDF layer is involved, and directly
constructed positioned lines where the layout engine itself is under test.
"""

from __future__ import annotations

import pytest

from app.integrations.documents.layout import (
    ROLE_FOOTER,
    ROLE_FORMULA,
    ROLE_HEADING,
    ROLE_PAGE_NUMBER,
    ROLE_PARAGRAPH,
    ROLE_TABLE,
    LineBox,
    Span,
    build_layout,
    first_strong_direction,
    layout_to_json,
    lines_from_words,
)
from app.integrations.documents.pdf import (
    TextChunk,
    _group_chunks_to_lines,
    extract_page_texts,
)
from app.tests.pdf_factory import make_pdf


def _chunk(text: str, x: float, y: float, width: float = 40.0, font_size: float = 12.0) -> TextChunk:
    return TextChunk(
        text=text, x=x, y=y, width=width, height=font_size * 1.2, font_size=font_size
    )


def _line(
    text: str,
    x: float,
    y: float,
    width: float | None = None,
    *,
    height: float = 12.0,
    font_size: float = 10.0,
    spans: list[Span] | None = None,
    direction: str = "ltr",
) -> LineBox:
    return LineBox(
        text=text,
        x=x,
        y=y,
        width=width if width is not None else max(len(text) * font_size * 0.5, 1.0),
        height=height,
        font_size=font_size,
        direction=direction,
        spans=spans or [],
    )


def _role_text(blocks) -> list[tuple[str, str]]:
    return [(block.role, block.text) for block in blocks]


# --------------------------------------------------------------------------- rotation
@pytest.mark.parametrize("rotation", [90, 270])
def test_sideways_pages_keep_line_order(tmp_path, rotation):
    lines = ["Alpha first line", "Beta second line", "Gamma third line"]
    path = tmp_path / f"rotate_{rotation}.pdf"
    path.write_bytes(
        make_pdf(
            [lines],
            rotation=rotation,
            media_box=(0.0, 0.0, 792.0, 612.0),
            start_x=72.0,
            start_y=520.0,
            line_spacing=20.0,
        )
    )
    page = extract_page_texts(path)[0]
    assert page.rotation == rotation
    assert page.text.splitlines() == lines
    # Display size is swapped for quarter turns.
    assert page.width == pytest.approx(612.0)
    assert page.height == pytest.approx(792.0)
    blocks = build_layout(
        page.lines,
        page_width=page.reading_width,
        page_height=page.reading_height,
        source="text",
    )
    order = [block.text for block in blocks if block.text]
    joined = " ".join(order)
    # Lines may legitimately merge into one paragraph; what must never change is
    # their order (a reversed axis would put Gamma first).
    assert joined == " ".join(lines)


def test_negative_origin_page_offsets_are_normalised(tmp_path):
    path = tmp_path / "negative.pdf"
    path.write_bytes(
        make_pdf(
            [["First hidden-origin line", "Second hidden-origin line"]],
            media_box=(-100.0, -50.0, 512.0, 742.0),
            start_x=-28.0,
            start_y=650.0,
        )
    )
    page = extract_page_texts(path)[0]
    assert page.text.splitlines() == [
        "First hidden-origin line",
        "Second hidden-origin line",
    ]
    assert all(line.x >= 0 for line in page.lines)
    assert all(line.y >= 0 for line in page.lines)


def test_crop_box_clips_hidden_text(tmp_path):
    path = tmp_path / "crop.pdf"
    path.write_bytes(
        make_pdf(
            [["Visible line inside the crop box", "Second visible line"]],
            crop_box=(100.0, 100.0, 500.0, 700.0),
            start_x=120.0,
            start_y=650.0,
            line_spacing=18.0,
            hidden_lines=[("HIDDEN OUTSIDE CROP", 20.0, 40.0)],
        )
    )
    page = extract_page_texts(path)[0]
    assert "HIDDEN" not in page.text
    assert "HIDDEN" not in page.raw_text
    assert page.text.splitlines()[0] == "Visible line inside the crop box"
    assert page.width == pytest.approx(400.0)
    assert page.height == pytest.approx(600.0)


# --------------------------------------------------------------------------- columns
def test_two_column_arabic_is_ordered_right_column_first():
    right = [
        _line(f"العمود الأيمن سطر {index}", 430, 90 + index * 24, 230, direction="rtl")
        for index in range(4)
    ]
    left = [
        _line(f"العمود الأيسر سطر {index}", 60, 90 + index * 24, 230, direction="rtl")
        for index in range(4)
    ]
    blocks = build_layout(
        right + left, page_width=740, page_height=420, source="text"
    )
    texts = [block.text for block in blocks]
    assert "العمود الأيمن سطر 0" in texts[0]
    first_left = next(i for i, text in enumerate(texts) if "العمود الأيسر" in text)
    last_right = max(i for i, text in enumerate(texts) if "العمود الأيمن" in text)
    assert first_left > last_right
    # No block may mix both columns.
    for block in blocks:
        assert not ("الأيمن" in block.text and "الأيسر" in block.text)


def test_single_column_page_is_not_split():
    lines = [
        _line(f"A normal full-width line number {index}", 72, 80 + index * 18, 460)
        for index in range(6)
    ]
    blocks = build_layout(lines, page_width=612, page_height=792, source="text")
    assert len({block.column for block in blocks}) == 1


# --------------------------------------------------------------------------- bidi
def test_mixed_bidi_line_keeps_direction_and_characters():
    text = "نظام DIN الألماني 1934"
    line = _line(text, 300, 100, 320, direction="rtl")
    blocks = build_layout([line], page_width=720, page_height=400, source="text")
    assert blocks[0].direction == "rtl"
    assert blocks[0].text == text  # never reversed or re-ordered inside the line


def test_first_strong_direction_skips_numbers_and_punctuation():
    assert first_strong_direction("1.1 التعرض Exposure") == "rtl"
    assert first_strong_direction("ISO 100: standard") == "ltr"
    assert first_strong_direction("(×2)") == "ltr"


def test_arabic_and_english_punctuation_round_trip():
    text = "النتيجة: 95%."
    line = _line(text, 400, 120, 180, direction="rtl")
    blocks = build_layout([line], page_width=720, page_height=400, source="text")
    assert blocks[0].text == text
    assert blocks[0].text.endswith(".")


# --------------------------------------------------------------------------- tables
def _cell(text: str, x: float, y: float, width: float, font: float = 10.0) -> Span:
    return Span(text=text, x=x, y=y, width=width, height=font * 1.2, font_size=font)


def test_rtl_table_keeps_row_column_relationships():
    rows = []
    header = [("النظام", 60), ("المقياس", 200), ("القيمة", 340)]
    data = [
        [("DIN", 60), ("لوغاريتمي", 200), ("21", 340)],
        [("ISO", 60), ("حسابي", 200), ("100", 340)],
        [("ASA", 60), ("حسابي", 200), ("50", 340)],
    ]
    for row_index, cells in enumerate([header, *data]):
        y = 120 + row_index * 24
        spans = [_cell(text, x, y, 110) for text, x in cells]
        rows.append(
            LineBox(
                text="   ".join(text for text, _x in cells),
                x=min(x for _t, x in cells),
                y=y,
                width=390,
                height=12,
                font_size=10,
                direction="rtl",
                spans=spans,
            )
        )
    blocks = build_layout(rows, page_width=740, page_height=420, source="text")
    tables = [block for block in blocks if block.role == ROLE_TABLE]
    assert tables, _role_text(blocks)
    table = tables[0].table
    assert table["rows"] == 4
    assert table["cols"] == 3
    assert table["rtl"] is True
    assert table["header"] == ["النظام", "المقياس", "القيمة"]
    assert table["header_logical"] == ["القيمة", "المقياس", "النظام"]
    # Every cell is associated with the correct row and column.
    by_key = {(cell["row"], cell["col"]): cell["text"] for cell in table["cells"]}
    assert by_key[(1, 0)] == "DIN"
    assert by_key[(2, 1)] == "حسابي"
    assert by_key[(3, 2)] == "50"


def test_numeric_footer_is_not_mistaken_for_a_table():
    lines = [
        _line(f"Body paragraph line {index}", 72, 80 + index * 18, 460)
        for index in range(5)
    ]
    lines.append(_line("Page 7 of 20", 72, 760, 90, height=10))
    blocks = build_layout(lines, page_width=612, page_height=792, source="text")
    assert not [block for block in blocks if block.role == ROLE_TABLE]
    assert any(block.role in {ROLE_FOOTER, ROLE_PAGE_NUMBER} for block in blocks)


# --------------------------------------------------------------------------- notation / formulas
def test_scientific_notation_codepoints_are_preserved():
    text = "H₂O  x²  ½  ①"
    line = _line(text, 80, 100, 200)
    blocks = build_layout([line], page_width=612, page_height=792, source="text")
    assert "H₂O" in blocks[0].text
    assert "x²" in blocks[0].text
    assert "½" in blocks[0].text
    assert "①" in blocks[0].text


@pytest.mark.parametrize(
    "text",
    ["H = E × t", "DIN = 18 + 10·log₁₀(S)", "S = 0.8 / H_m", "x = (a + b) / 2"],
)
def test_equations_are_kept_as_single_formula_blocks(text):
    lines = [
        _line("A paragraph before the equation.", 72, 90, 300),
        _line(text, 72, 120, 320, height=14),
        _line("A paragraph after the equation.", 72, 160, 300),
    ]
    blocks = build_layout(lines, page_width=612, page_height=792, source="text")
    formulas = [block for block in blocks if block.role == ROLE_FORMULA]
    assert formulas, _role_text(blocks)
    assert formulas[0].text == text


def test_ligature_chunks_do_not_add_or_drop_word_boundaries():
    chunks = [
        _chunk("Definitions", x=80, y=700, width=70),
        _chunk("of", x=155, y=700, width=16),
        _chunk("\ufb01", x=176, y=700, width=8),
        _chunk("ne", x=186, y=700, width=14),
        _chunk("structure", x=204, y=700, width=60),
    ]
    assert _group_chunks_to_lines(chunks) == ["Definitions of fine structure"]


# --------------------------------------------------------------------------- false positives
def test_healthy_english_page_has_no_false_layout_blocks():
    paragraph_lines = [
        _line("Photographic sensitometry is the science of measuring light response.", 72, 100, 470),
        _line("It relates exposure to density under standardised development.", 72, 118, 470),
        _line("Consistent results require calibrated instruments and careful work.", 72, 136, 470),
    ]
    blocks = build_layout(
        paragraph_lines,
        page_width=612,
        page_height=792,
        source="text",
        image_count=1,
    )
    assert not [block for block in blocks if block.role == ROLE_TABLE]
    assert not [block for block in blocks if block.role == ROLE_FORMULA]
    assert not [block for block in blocks if block.role == "figure"]
    assert all(block.column == -1 for block in blocks)


def test_layout_snapshot_is_json_serialisable():
    blocks = build_layout(
        [_line("Heading text", 72, 80, 200, height=18)],
        page_width=612,
        page_height=792,
        source="text",
    )
    payload = layout_to_json(blocks)
    assert payload["version"] == "layout-1.1"
    assert payload["direction"] in {"ltr", "rtl"}
    assert payload["block_count"] == len(blocks)
    assert isinstance(payload["blocks"][0]["bbox"], list)


def test_ocr_words_are_not_resorted_by_x_position():
    class Word:
        def __init__(self, text, left, width=40):
            self.text = text
            self.left = left
            self.top = 100
            self.width = width
            self.height = 12
            self.confidence = 90.0
            self.page_num = 1
            self.block_num = 1
            self.par_num = 1
            self.line_num = 1

    # Tesseract emits RTL words in logical order with descending x.
    words = [Word("نظام", 300), Word("DIN", 240), Word("الألماني", 150)]
    lines = lines_from_words(words)
    assert len(lines) == 1
    assert lines[0].text == "نظام DIN الألماني"
    assert lines[0].direction == "rtl"


def test_header_and_heading_are_distinguished():
    lines = [
        _line("Introduction", 72, 30, 150, height=10),
        _line("Chapter 1 Introduction to Cell Biology", 72, 80, 400, height=20),
        _line("Body text that explains the chapter.", 72, 120, 400),
    ]
    blocks = build_layout(lines, page_width=612, page_height=792, source="text")
    roles = [block.role for block in blocks]
    assert roles[0] in {"header", "paragraph"}
    assert ROLE_HEADING in roles
    assert ROLE_PARAGRAPH in roles


# --------------------------------------------------------------------------- row bands
def _fragment(text: str, x: float, y: float, width: float) -> LineBox:
    return LineBox(
        text=text,
        x=x,
        y=y,
        width=width,
        height=11.4,
        font_size=10.0,
        direction="ltr",
        spans=[Span(text=text, x=x, y=y, width=width, height=11.4, font_size=10.0)],
    )


def test_fragmented_table_rows_merge_into_one_table():
    """Real producers emit a table row as cells on slightly different baselines."""
    header = [
        _fragment("Year", 60.8, 608.1, 30.0),
        _fragment("Milestone", 140.0, 608.1, 90.0),
        _fragment("Significance", 300.0, 608.1, 110.0),
    ]
    rows = [
        [
            _fragment("1890", 60.8, 642.6, 30.0),
            _fragment("Hurter & Driffield", 140.0, 635.1, 120.0),
            _fragment("Established the first response curve", 300.0, 635.1, 200.0),
        ],
        [
            _fragment("1934", 60.8, 683.9, 30.0),
            _fragment("DIN Standard 4512", 140.0, 676.4, 120.0),
            _fragment("Logarithmic sensitivity scale in Germany", 300.0, 676.4, 210.0),
        ],
        [
            _fragment("1960s", 60.8, 717.6, 34.0),
            _fragment("ASA Standard", 140.0, 717.6, 90.0),
            _fragment("Linear arithmetic scale", 300.0, 717.6, 160.0),
        ],
    ]
    fragments = header + [line for row in rows for line in row]
    blocks = build_layout(fragments, page_width=612, page_height=792, source="text")
    tables = [block for block in blocks if block.role == ROLE_TABLE]
    assert tables, _role_text(blocks)
    table = tables[0].table
    assert table["rows"] == 4
    assert table["cols"] == 3
    assert table["header"] == ["Year", "Milestone", "Significance"]
    by_key = {(cell["row"], cell["col"]): cell["text"] for cell in table["cells"]}
    assert by_key[(1, 0)] == "1890"
    assert by_key[(2, 1)] == "DIN Standard 4512"
    assert by_key[(3, 2)] == "Linear arithmetic scale"


def test_table_page_is_not_word_gutter_split():
    """A page with both a table and a two-column section keeps table rows whole."""
    fragments = [
        _fragment("System", 60.0, 120.0, 50.0),
        _fragment("Scale", 220.0, 120.0, 50.0),
        _fragment("Value", 380.0, 120.0, 50.0),
    ]
    for index in range(3):
        y = 150 + index * 28
        fragments.extend(
            [
                _fragment(f"SYS{index}", 60.0, y + 7, 50.0),
                _fragment("logarithmic", 220.0, y, 80.0),
                _fragment(str(10 + index), 380.0, y, 30.0),
            ]
        )
    # Two-column prose lower on the page would normally trigger a word gutter.
    for index in range(5):
        y = 300 + index * 18
        fragments.append(_fragment(f"Left column prose {index}", 60.0, y, 200.0))
        fragments.append(_fragment(f"Right column prose {index}", 340.0, y, 200.0))
    blocks = build_layout(fragments, page_width=612, page_height=792, source="text")
    tables = [block for block in blocks if block.role == ROLE_TABLE]
    assert tables, _role_text(blocks)
    assert tables[0].table["rows"] == 4
    assert tables[0].table["cols"] == 3
    assert not any("SYS0" in block.text and "Right column" in block.text for block in blocks)


def test_bare_numbers_mid_page_are_not_page_numbers():
    lines = [
        _line("Body paragraph before the number.", 72, 100, 400),
        _line("1934", 300, 300, 30),
        _line("Body paragraph after the number.", 72, 340, 400),
    ]
    blocks = build_layout(lines, page_width=612, page_height=792, source="text")
    assert not [block for block in blocks if block.role == ROLE_PAGE_NUMBER]


