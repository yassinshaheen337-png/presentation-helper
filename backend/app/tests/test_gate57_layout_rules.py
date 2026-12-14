"""Gate 5.7 synthetic edge cases for the reusable layout rules.

These fixtures isolate the geometry classes that broke on the real books:
wrapped/multi-baseline rows, cells whose edges touch, footer captions, and
card grids that used to be mistaken for tables.
"""

from __future__ import annotations

from app.integrations.documents.layout import (
    ROLE_FOOTER,
    ROLE_TABLE,
    LineBox,
    Span,
    build_layout,
)


def _cell(text: str, x: float, y: float, width: float, height: float = 11.4) -> LineBox:
    return LineBox(
        text=text,
        x=x,
        y=y,
        width=width,
        height=height,
        font_size=10.0,
        direction="ltr",
        spans=[Span(text=text, x=x, y=y, width=width, height=height, font_size=10.0)],
    )


def _multi(*cells: LineBox) -> LineBox:
    """One baseline carrying several card labels, as OCR emits them."""
    spans = [span for cell in cells for span in cell.spans]
    spans.sort(key=lambda span: span.x)
    left = min(span.x for span in spans)
    right = max(span.right for span in spans)
    return LineBox(
        text="   ".join(cell.text for cell in cells),
        x=left,
        y=min(cell.y for cell in cells),
        width=max(right - left, 1.0),
        height=max(cell.height for cell in cells),
        font_size=10.0,
        direction="ltr",
        spans=spans,
    )


def _tables(blocks: list) -> list:
    return [block for block in blocks if block.role == ROLE_TABLE]


def test_touching_formula_cell_still_splits_on_repeated_column_edge():
    """A formula cell ending 3 px before the next column is not one cell."""
    header = [
        _cell("System", 60.0, 100.0, 60.0),
        _cell("Type", 150.0, 100.0, 50.0),
        _cell("Formula", 230.0, 100.0, 70.0),
        _cell("Equivalent", 447.0, 100.0, 90.0),
    ]
    rows = []
    for index in range(3):
        y = 132.0 + index * 34
        rows.extend(
            [
                _cell(f"SYS{index}", 60.0, y, 60.0),
                _cell("Arithmetic", 150.0, y, 70.0),
                _cell(f"long formula text number {index}", 230.0, y, 214.0),
                _cell(f"EQUIV{index}", 447.0, y, 60.0),
            ]
        )
    blocks = build_layout(header + rows, page_width=595, page_height=842, source="text")
    tables = _tables(blocks)
    assert tables
    table = tables[0].table
    assert (table["rows"], table["cols"]) == (4, 4)
    grid = {(cell["row"], cell["col"]): cell["text"] for cell in table["cells"]}
    assert grid[(1, 3)] == "EQUIV0"
    assert grid[(3, 3)] == "EQUIV2"


def test_multiline_row_fragments_merge_before_table_detection():
    """Cells on slightly different baselines still form one row."""
    header = [
        _cell("Year", 60.0, 600.0, 30.0),
        _cell("Event", 140.0, 600.0, 60.0),
        _cell("Meaning", 300.0, 600.0, 80.0),
    ]
    rows = []
    for index in range(3):
        y = 632.0 + index * 34
        rows.extend(
            [
                _cell(str(1900 + index), 60.0, y + 7, 30.0),
                _cell(f"Event {index}", 140.0, y, 60.0),
                _cell(f"Wrapped meaning {index}", 300.0, y, 150.0),
            ]
        )
    blocks = build_layout(header + rows, page_width=595, page_height=842, source="text")
    tables = _tables(blocks)
    assert tables
    table = tables[0].table
    assert (table["rows"], table["cols"]) == (4, 3)
    grid = {(cell["row"], cell["col"]): cell["text"] for cell in table["cells"]}
    assert grid[(1, 0)] == "1900"
    assert grid[(3, 0)] == "1902"


def test_footer_caption_is_not_absorbed_into_bottom_table():
    fragments = [
        _cell("Year", 60.0, 640.0, 30.0),
        _cell("Event", 140.0, 640.0, 60.0),
        _cell("Meaning", 300.0, 640.0, 80.0),
    ]
    for index in range(4):
        y = 670.0 + index * 20
        fragments.extend(
            [
                _cell(str(1950 + index), 60.0, y, 30.0),
                _cell(f"Event {index}", 140.0, y, 60.0),
                _cell(f"Meaning {index}", 300.0, y, 90.0),
            ]
        )
    fragments.append(_cell("Textbook   Page 1 of 5", 51.0, 793.8, 500.0, height=10.5))
    blocks = build_layout(fragments, page_width=595, page_height=842, source="text")
    tables = _tables(blocks)
    assert tables
    table = tables[0].table
    assert (table["rows"], table["cols"]) == (5, 3)
    assert "Page 1 of 5" not in table["row_text"]
    assert any(block.role == ROLE_FOOTER for block in blocks)


def test_three_card_headings_are_columns_not_a_table():
    fragments = [
        _multi(
            _cell("SHOULDER REGION", 60.0, 220.0, 110.0),
            _cell("STRAIGHT LINE", 270.0, 220.0, 100.0),
            _cell("TOE REGION", 490.0, 220.0, 80.0),
        )
    ]
    # Card bodies are ragged prose, not a grid: widths and left edges drift.
    cards = [(490.0, 140.0, "toe"), (270.0, 155.0, "straight"), (60.0, 175.0, "shoulder")]
    ordinals = ["first", "second", "third"]
    for index in range(3):
        y = 245.0 + index * 16
        for anchor, width, name in cards:
            fragments.append(
                _cell(
                    f"{name} region body sentence the {ordinals[index]} with several words",
                    anchor + index * 3,
                    y,
                    width - index * 4,
                )
            )
    blocks = build_layout(fragments, page_width=720, page_height=405, source="ocr")
    assert not _tables(blocks)
    columns = {block.column for block in blocks if block.column >= 0}
    assert len(columns) == 3
    texts = [block.text for block in blocks]
    assert not any("TOE REGION" in text and "SHOULDER REGION" in text for text in texts)
