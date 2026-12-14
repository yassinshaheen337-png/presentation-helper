"""Gate 5.7 regressions against the two original books.

These tests use the exact source PDFs recorded in the Gate 5.4/5.6 provenance
and skip only when those external files are absent. Synthetic fixtures live in
``test_gate57_layout_rules.py``; they exercise the reusable rules but do not by
themselves justify the gate verdict.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.integrations.documents.layout import ROLE_FOOTER, ROLE_FORMULA, ROLE_TABLE, build_layout
from app.integrations.documents.pdf import PageText, extract_page_texts

ARABIC = Path(r"C:\Users\BAHR-STOR\Documents\AAI\photographic_sensitometry [Autosaved].pdf")
ENGLISH = Path(r"C:\Users\BAHR-STOR\Documents\temp\Photographic Sensitometry - Educational Book.pdf")

requires_arabic = pytest.mark.skipif(
    not ARABIC.exists(), reason="original Arabic book is not present"
)
requires_english = pytest.mark.skipif(
    not ENGLISH.exists(), reason="original English book is not present"
)


@pytest.fixture(scope="module")
def english_pages() -> dict[int, PageText]:
    if not ENGLISH.exists():
        pytest.skip("original English book is not present")
    return {page.page_number: page for page in extract_page_texts(ENGLISH, max_pages=10)}


@pytest.fixture(scope="module")
def arabic_pages() -> dict[int, PageText]:
    if not ARABIC.exists():
        pytest.skip("original Arabic book is not present")
    return {page.page_number: page for page in extract_page_texts(ARABIC, max_pages=60)}


def _blocks(page: PageText) -> list:
    return build_layout(
        page.lines,
        page_width=page.reading_width or page.width,
        page_height=page.reading_height or page.height,
        source="text",
    )


def _tables(blocks: list) -> list:
    return [block for block in blocks if block.role == ROLE_TABLE]


def _grid(table: dict) -> dict[tuple[int, int], str]:
    return {(cell["row"], cell["col"]): cell["text"] for cell in table["cells"]}


# --------------------------------------------------------------------------- Arabic
@requires_arabic
def test_ar11_has_no_false_table(arabic_pages):
    """AR 11 is a slide about DIN: formula and example row, no table."""
    blocks = _blocks(arabic_pages[11])
    assert not _tables(blocks)
    assert any(block.role == ROLE_FORMULA for block in blocks)


@requires_arabic
def test_ar15_conversion_table_is_8x4(arabic_pages):
    blocks = _blocks(arabic_pages[15])
    tables = _tables(blocks)
    assert len(tables) == 1
    table = tables[0].table
    assert (table["rows"], table["cols"]) == (8, 4)
    assert table["header_logical"] == ["ISO", "ASA", "DIN", "GOST"]
    grid = _grid(table)
    assert grid[(1, 0)] == "22"
    assert grid[(7, 3)] == "1600"
    # The explanatory formula beside the table must not become a 5th column.
    assert all(cell["col"] < 4 for cell in table["cells"])


@requires_arabic
def test_ar41_three_cards_without_false_table(arabic_pages):
    blocks = _blocks(arabic_pages[41])
    assert not _tables(blocks)
    columns = {block.column for block in blocks if block.column >= 0}
    assert len(columns) == 3
    texts = [block.text for block in blocks]
    toe = [text for text in texts if "TOE REGION" in text]
    straight = [text for text in texts if "STRAIGHT" in text]
    shoulder = [text for text in texts if "SHOULDER REGION" in text]
    assert toe and straight and shoulder
    # Card text must not be interleaved into a single block.
    assert not any("TOE REGION" in text and "SHOULDER REGION" in text for text in texts)


# --------------------------------------------------------------------------- English
@requires_english
def test_en1_history_table_is_5x3_without_footer(english_pages):
    blocks = _blocks(english_pages[1])
    tables = _tables(blocks)
    assert len(tables) == 1
    table = tables[0].table
    assert (table["rows"], table["cols"]) == (5, 3)
    assert table["header"][0] == "Year"
    assert "Milestone" in table["header"]
    assert "Page 1 of 5" not in table["row_text"]
    assert any(block.role == ROLE_FOOTER for block in blocks)
    grid = _grid(table)
    assert grid[(1, 0)] == "1890"
    assert grid[(4, 1)] == "ISO 6 / ISO 5800"


@requires_english
def test_en2_standards_4x4_and_lab_5x3(english_pages):
    blocks = _blocks(english_pages[2])
    tables = _tables(blocks)
    dims = {(table.table["rows"], table.table["cols"]) for table in tables}
    assert dims == {(4, 4), (5, 3)}
    standards = next(table.table for table in tables if table.table["cols"] == 4)
    assert standards["header_logical"] == [
        "System",
        "Scale Type",
        "Formula / Rule",
        "Standard Equivalent",
    ]
    grid = _grid(standards)
    assert grid[(1, 0)] == "ISO (International)"
    assert grid[(1, 3)] == "ISO 100/21°"
    assert grid[(3, 3)].startswith("90 GOST")


@requires_english
def test_en3_positive_control_columns_and_formulas(english_pages):
    blocks = _blocks(english_pages[3])
    assert not _tables(blocks)
    columns = {block.column for block in blocks if block.column >= 0}
    assert {0, 1}.issubset(columns)
    formulas = [block.text for block in blocks if block.role == ROLE_FORMULA]
    assert any("H = E" in text for text in formulas)
    assert any("D = log" in text for text in formulas)


@requires_english
def test_en4_photometry_table_is_5x3(english_pages):
    blocks = _blocks(english_pages[4])
    tables = _tables(blocks)
    assert len(tables) == 1
    table = tables[0].table
    assert (table["rows"], table["cols"]) == (5, 3)
    assert table["header"] == ["Property", "Radiometry", "Photometry"]
    assert "Page 4 of 5" not in table["row_text"]


@requires_english
def test_en5_formula_table_and_separate_application_columns(english_pages):
    blocks = _blocks(english_pages[5])
    tables = _tables(blocks)
    assert len(tables) == 1
    assert (tables[0].table["rows"], tables[0].table["cols"]) == (5, 3)
    texts = [block.text for block in blocks]
    still = next(text for text in texts if "Still Photography" in text)
    medical = next(text for text in texts if "Medical Radiography" in text)
    assert still != medical
    assert "Medical Radiography" not in still
    assert "Still Photography" not in medical
    # The two application columns must not share body paragraphs.
    assert not any(
        "Ensures accurate" in text and "Calibrates X-ray" in text for text in texts
    )
