"""Spatial layout analysis and reading order.

This module is deliberately dependency-free. It works on positioned spans (PDF
text chunks or Tesseract TSV words) and produces typed blocks with a
layout-aware reading order:

* headings, paragraphs, list items, tables, formulas, captions, figures,
* running headers, footers and page numbers,
* multi-column regions detected from block geometry,
* RTL/LTR block direction from the first strong character (never by reversing
  whole strings).

Coordinates are top-down pixels/points: x grows right, y grows down. PDF
coordinates are converted before they reach this module.

No text is reordered inside a line: the extractor/OCR engine already emits
logical-order text. Only block and line order is changed here.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from statistics import median

from app.integrations.documents.text_processing import ARABIC_RE, LATIN_RE

# --------------------------------------------------------------------------- roles
ROLE_HEADING = "heading"
ROLE_PARAGRAPH = "paragraph"
ROLE_LIST_ITEM = "list_item"
ROLE_TABLE = "table"
ROLE_FORMULA = "formula"
ROLE_CAPTION = "caption"
ROLE_FIGURE = "figure"
ROLE_HEADER = "header"
ROLE_FOOTER = "footer"
ROLE_PAGE_NUMBER = "page_number"

RUNNING_ROLES = frozenset({ROLE_HEADER, ROLE_FOOTER, ROLE_PAGE_NUMBER})

HEADING_NUMBER_RE = re.compile(
    r"^(\d{1,3}(\.\d{1,3})*[\.\)\-:]?\s+|chapter\s+|فصل\s+|الباب\s+|الوحدة\s+|الدرس\s+|مبحث\s+)",
    re.IGNORECASE,
)
BULLET_RE = re.compile(r"^([•●▪◦‣\-–—*]|\d{1,2}[\.\)]|[أ-ي][\.\)])\s+")
PAGE_NUMBER_RE = re.compile(
    r"^(?:page|p\.?)\s*\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?$"
    r"|^\d{1,4}\s*(?:of|/)\s*\d{1,4}$"
    r"|^(?:صفحة|الصفحة)\s*[\d٠-٩]+(?:\s*(?:من|/)\s*[\d٠-٩]+)?$"
    r"|^[\d٠-٩]+\s*(?:من|/)\s*[\d٠-٩]+$"
    r"|^[\d٠-٩]+\s*(?:صفحة|الصفحة)$",
    re.IGNORECASE,
)
CAPTION_RE = re.compile(
    r"^(figure|fig\.|table|chart|diagram|شكل|جدول|صورة|مخطط)\s*[\d٠-٩.:\-]",
    re.IGNORECASE,
)
SENTENCE_END = (".", "؟", "?", "!", ":", "؛", ";")
NUMBER_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?%?")
MATH_CHARS = set("=×÷·−±<>√∑∏≈≠≤≥∞^_°%→←⇄+/*\\")
SUB_SUPER_CHARS = set("₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹½¼¾²³¹")
CIRCLED_NUMBERS = set(chr(code) for code in range(0x2460, 0x2474))
FORMULA_HINT_RE = re.compile(
    r"(\blog\s*10\b|\blog\b\s*\(|\blog\s*[₀-₉⁰-⁹]?|H_m|D\s*=|S\s*=|ISO\s*[≈=]"
    r"|[\w)]\s*\^\s*[\(\d\-]|\\times|\\frac|[A-Za-z]\s*=\s*[-\d(])",
    re.IGNORECASE,
)
_STRONG_AR = re.compile(r"[\u0621-\u064A]")
_STRONG_LATIN = re.compile(r"[A-Za-z]")


@dataclass(slots=True)
class Span:
    text: str
    x: float
    y: float
    width: float
    height: float
    font_size: float = 0.0
    confidence: float = 1.0

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height


@dataclass(slots=True)
class LineBox:
    text: str
    x: float
    y: float
    width: float
    height: float
    font_size: float
    direction: str = "ltr"
    spans: list[Span] = field(default_factory=list)
    confidence: float = 1.0

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height

    @property
    def center(self) -> float:
        return self.x + self.width / 2


@dataclass(slots=True)
class LayoutBlock:
    role: str
    text: str
    x: float
    y: float
    width: float
    height: float
    direction: str = "ltr"
    level: int = 0
    column: int = -1
    order: int = 0
    confidence: float = 0.9
    needs_review: bool = False
    table: dict | None = None
    meta: dict = field(default_factory=dict)

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height

    def bbox(self) -> str:
        return f"{self.x:.1f},{self.y:.1f},{max(self.width, 1):.1f},{max(self.height, 1):.1f}"

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "text": self.text,
            "bbox": [round(self.x, 1), round(self.y, 1), round(self.width, 1), round(self.height, 1)],
            "direction": self.direction,
            "level": self.level,
            "column": self.column,
            "order": self.order,
            "confidence": self.confidence,
            "needs_review": self.needs_review,
            "table": self.table,
            "meta": self.meta,
        }


# --------------------------------------------------------------------------- geometry
def topdown_point(x: float, y: float, crop_box: tuple[float, float, float, float],
                  rotation: int) -> tuple[float, float, float, float]:
    """Map a bottom-up PDF point to top-down display space.

    Returns ``(x, y, display_width, display_height)``. CropBox clipping and
    90/180/270 rotation are applied here, before any layout analysis.
    """
    left, bottom, right, top = crop_box
    width = max(right - left, 1e-6)
    height = max(top - bottom, 1e-6)
    x -= left
    y -= bottom
    rotation %= 360
    if rotation == 90:
        dx, dy, dw, dh = y, width - x, height, width
    elif rotation == 180:
        dx, dy, dw, dh = width - x, height - y, width, height
    elif rotation == 270:
        dx, dy, dw, dh = height - y, x, height, width
    else:
        dx, dy, dw, dh = x, y, width, height
    return dx, dh - dy, dw, dh


def inside_crop(x: float, y: float, crop_box: tuple[float, float, float, float],
                tolerance: float = 2.0) -> bool:
    left, bottom, right, top = crop_box
    return (
        left - tolerance <= x <= right + tolerance
        and bottom - tolerance <= y <= top + tolerance
    )


# --------------------------------------------------------------------------- direction
def first_strong_direction(text: str, default: str = "ltr") -> str:
    """Return ``rtl`` or ``ltr`` using the first strong character.

    Digits, punctuation, and math symbols are neutral, so ``1.1 التعرض`` reads
    RTL while ``ISO 100`` reads LTR.
    """
    for char in text:
        if _STRONG_AR.match(char):
            return "rtl"
        if _STRONG_LATIN.match(char):
            return "ltr"
    return default


def page_direction(lines: list[LineBox]) -> str:
    arabic = sum(len(ARABIC_RE.findall(line.text)) for line in lines)
    latin = sum(len(LATIN_RE.findall(line.text)) for line in lines)
    if arabic == 0 and latin == 0:
        return "ltr"
    return "rtl" if arabic > latin else "ltr"


# --------------------------------------------------------------------------- predicates
def _is_page_number(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if PAGE_NUMBER_RE.match(stripped):
        return True
    if re.fullmatch(r"[\d٠-٩]{1,4}", stripped):
        return True
    return False


def _is_table_row(line: LineBox) -> bool:
    text = line.text.strip()
    if not text:
        return False
    if re.search(r"\S {3,}\S", text) and len(text) > 8:
        return True
    tokens = text.split()
    if len(tokens) < 3:
        return False
    numeric = sum(1 for token in tokens if NUMBER_RE.fullmatch(token))
    return numeric >= 3 and numeric / len(tokens) >= 0.5


def formula_score(text: str) -> float:
    """Score how much a line looks like a formula or scientific notation.

    Deliberately conservative: a lone symbol or a unit label is not a formula.
    ``=``, arithmetic operators next to digits, sub/superscripts, and common
    notation hints all add evidence.
    """
    stripped = text.strip()
    if not stripped:
        return 0.0
    math = sum(1 for char in stripped if char in MATH_CHARS)
    digits = sum(1 for char in stripped if char.isdigit())
    subs = sum(1 for char in stripped if char in SUB_SUPER_CHARS)
    circled = sum(1 for char in stripped if char in CIRCLED_NUMBERS)
    score = 0.0
    if "=" in stripped:
        score += 0.45
        if math >= 2:
            # ``H = E × t`` is a formula even without digits.
            score += 0.2
    if math and digits:
        score += 0.2
    if subs:
        score += 0.25
    if subs >= 2:
        # Repeated sub/superscripts mark scientific notation such as H₂O or x².
        score += 0.15
    if circled:
        # Circled enumeration (①…) only appears in formula/notation context here.
        score += 0.25
    if FORMULA_HINT_RE.search(stripped):
        score += 0.3
    if re.search(r"\([^)]*[-+×÷*/=][^)]*\)", stripped):
        score += 0.15
    words = stripped.split()
    if words:
        numeric = sum(1 for word in words if NUMBER_RE.fullmatch(word))
        if math and numeric / len(words) >= 0.5:
            score += 0.15
    return round(min(score, 1.0), 3)


def _is_formula(line: LineBox) -> bool:
    score = formula_score(line.text)
    return score >= 0.6 and not line.text.strip().endswith(SENTENCE_END)


def _is_bullet(text: str) -> bool:
    return bool(BULLET_RE.match(text.strip()))


_RUNNING_RATIO_RE = re.compile(
    r"(?:^|[\s·|•—–-])\d{1,4}\s*/\s*\d{1,4}(?=$|[\s·|•—–-])(?![°\d])"
)


def _is_running_label(text: str) -> bool:
    """Running footer/header label such as ``11 / 55 · DIN SYSTEM``.

    The page/total ratio must stand as its own token. A ratio such as
    ``ISO 100/21°`` inside a table cell is content, not a running label, and
    must not stop table detection.
    """
    stripped = text.strip()
    if not stripped or len(stripped) > 160:
        return False
    return bool(_RUNNING_RATIO_RE.search(stripped))


_FOOTER_TEXT_RE = re.compile(
    r"\bpage\s+\d{1,4}\s*(?:of|/)\s*\d{1,4}\b", re.IGNORECASE
)


def _is_footer_text(text: str) -> bool:
    """Running footer/header caption such as ``Textbook   Page 1 of 5``.

    Matching on the caption itself keeps a real table that happens to sit at
    the bottom of a page. A page-size position rule alone would discard it.
    """
    stripped = text.strip()
    if not stripped or len(stripped) > 200:
        return False
    return bool(_FOOTER_TEXT_RE.search(stripped))


def _has_strong_char(text: str) -> bool:
    return any(_STRONG_AR.match(char) or _STRONG_LATIN.match(char) or char.isdigit() for char in text)


# --------------------------------------------------------------------------- tables
def _line_cells(line: LineBox) -> list[Span]:
    """Split a positioned line into cell spans.

    Gaps are measured against the *running right edge* of the group, not just
    the previous span. PDF producers emit wrapped cells and ligature fragments
    on slightly different baselines, so spans overlap horizontally; comparing
    only against the last span turns those overlaps into false column breaks.

    When the line carries real spans, the rendered text gap fallback is never
    used. The text renderer joins distant fragments with three spaces, and
    splitting on those would fabricate table cells inside ordinary prose.
    """
    spans = sorted(line.spans, key=lambda span: span.x) if line.spans else []
    if spans:
        cells: list[Span] = []
        group = [spans[0]]
        group_right = spans[0].right
        for current in spans[1:]:
            gap = current.x - group_right
            threshold = max(1.8 * max(current.font_size, line.font_size), 8.0)
            if gap > threshold:
                cells.append(_merge_spans(group, line))
                group = [current]
                group_right = current.right
            else:
                group.append(current)
                group_right = max(group_right, current.right)
        cells.append(_merge_spans(group, line))
        return cells if len(cells) >= 2 else []
    # No positioned spans: only wide rendered gaps can indicate cells.
    text = line.text
    parts = [part.strip() for part in re.split(r"\s{3,}", text) if part.strip()]
    if len(parts) < 2:
        return []
    width = line.width / len(parts)
    return [
        Span(part, line.x + index * width, line.y, width, line.height, line.font_size)
        for index, part in enumerate(parts)
    ]


def _merge_spans(spans: list[Span], line: LineBox) -> Span:
    if len(spans) == 1:
        return spans[0]
    left = min(span.x for span in spans)
    right = max(span.right for span in spans)
    return Span(
        text=" ".join(span.text for span in spans if span.text.strip()),
        x=left,
        y=line.y,
        width=max(right - left, 1.0),
        height=line.height,
        font_size=line.font_size,
    )


def _cluster_anchors(values: list[float], tolerance: float) -> list[float]:
    """Cluster 1-D anchor positions into ordered column anchors."""
    ordered = sorted(values)
    clusters: list[list[float]] = []
    for value in ordered:
        if clusters and value - clusters[-1][-1] <= tolerance:
            clusters[-1].append(value)
        else:
            clusters.append([value])
    return [sum(cluster) / len(cluster) for cluster in clusters]


def _rows_are_rtl(rows: list[LineBox]) -> bool:
    arabic = sum(len(ARABIC_RE.findall(row.text)) for row in rows)
    latin = sum(len(LATIN_RE.findall(row.text)) for row in rows)
    return arabic > latin


def _cells_with_anchor_splits(
    line: LineBox, anchor_values: list[float], rtl: bool, tolerance: float
) -> list[Span]:
    """Split a row into cells, also cutting where a span aligns to a column.

    A wrapped formula cell and the next column can touch (a 3-point gap), so a
    pure whitespace threshold fuses them. Columns are still visible because the
    next cell's edge repeats down the table. When a span starts exactly on a
    known column edge, the cell is cut there even if the gap is narrow.
    """
    spans = sorted(line.spans, key=lambda span: span.x) if line.spans else []
    if not spans:
        return _line_cells(line)
    groups: list[list[Span]] = []
    group = [spans[0]]
    group_right = spans[0].right
    group_anchor = next(
        (value for value in anchor_values if abs((spans[0].right if rtl else spans[0].x) - value) <= tolerance),
        None,
    )
    for current in spans[1:]:
        gap = current.x - group_right
        threshold = max(1.8 * max(current.font_size, line.font_size), 8.0)
        position = current.right if rtl else current.x
        aligned = next((value for value in anchor_values if abs(position - value) <= tolerance), None)
        column_break = (
            aligned is not None
            and group_anchor is not None
            and abs(aligned - group_anchor) > tolerance
            and (aligned > group_anchor if not rtl else aligned < group_anchor)
        )
        if gap > threshold or column_break:
            groups.append(group)
            group = [current]
            group_right = current.right
            group_anchor = aligned
        else:
            group.append(current)
            group_right = max(group_right, current.right)
            if group_anchor is None:
                group_anchor = aligned
    groups.append(group)
    return [_merge_spans(members, line) for members in groups]


def build_table(rows: list[LineBox], page_width: float) -> dict | None:
    """Build a row/column table from positioned rows, preserving cells.

    Columns are anchored on a cell edge rather than a cell centre: table
    columns are edge-aligned, while wrapped cells have wildly different widths
    and therefore different centres. Left edges anchor LTR tables; right edges
    anchor RTL tables. A column must be present in nearly every row, otherwise
    a prose sidebar beside the table becomes a phantom column.
    """
    row_cells = [_line_cells(row) for row in rows]
    present = [(row, cells) for row, cells in zip(rows, row_cells, strict=False) if len(cells) >= 2]
    if len(present) < 2:
        return None
    rtl = _rows_are_rtl([row for row, _cells in present])
    tolerance = max(page_width * 0.03, 8.0)

    def anchor(cell: Span) -> float:
        return cell.right if rtl else cell.x

    anchors: list[float] = []
    for _row, cells in present:
        anchors.extend(anchor(cell) for cell in cells)
    if not anchors:
        return None
    column_anchors = _cluster_anchors(anchors, tolerance)
    if len(column_anchors) < 3:
        return None

    # Second pass: cut cells that touch a neighbouring column but whose spans
    # line up with that column's edge.
    split_tolerance = max(page_width * 0.015, 4.0)
    refined: list[tuple[LineBox, list[Span]]] = []
    for row, _cells in present:
        cells = _cells_with_anchor_splits(row, column_anchors, rtl, split_tolerance)
        if len(cells) >= 2:
            refined.append((row, cells))
    present = refined
    if len(present) < 2:
        return None

    def column_of(cell: Span) -> int:
        position = anchor(cell)
        return min(range(len(column_anchors)), key=lambda i: abs(column_anchors[i] - position))

    row_count = len(present)
    support = [0] * len(column_anchors)
    for _row, cells in present:
        for column in {column_of(cell) for cell in cells}:
            support[column] += 1

    # A real column appears in almost every row. A caption or prose sidebar may
    # align with a few rows, but it is not part of the grid.
    minimum = max(2, int(round(0.8 * row_count - 0.4)))
    keep = [index for index, count in enumerate(support) if count >= minimum]
    if len(keep) < 3:
        return None
    remap = {old: new for new, old in enumerate(keep)}
    kept_anchors = [column_anchors[index] for index in keep]
    gap = (kept_anchors[-1] - kept_anchors[0]) / max(len(kept_anchors) - 1, 1)
    assign_tolerance = max(tolerance, gap * 0.6)

    cells_out: list[dict] = []
    row_texts: list[str] = []
    header_cells: list[str] = [""] * len(kept_anchors)
    for row_index, (row, cells) in enumerate(present):
        by_column: dict[int, tuple[str, float]] = {}
        for cell in cells:
            column = column_of(cell)
            if column not in remap:
                continue
            if abs(column_anchors[column] - anchor(cell)) > assign_tolerance:
                continue
            text = cell.text.strip()
            if not text:
                continue
            new_column = remap[column]
            previous_text, previous_x = by_column.get(new_column, ("", cell.x))
            by_column[new_column] = (
                (previous_text + " " + text).strip(),
                min(previous_x, cell.x),
            )
        for column, (text, cell_x) in sorted(by_column.items()):
            cells_out.append(
                {"row": row_index, "col": column, "text": text, "x": round(cell_x, 1)}
            )
            if row_index == 0:
                header_cells[column] = text
        # Keep the complete row text so no source text is lost when a prose
        # fragment is excluded from the structural grid.
        row_texts.append(" | ".join(text for _c, (text, _x) in sorted(by_column.items())))
        if not by_column:
            row_texts[-1] = row.text.strip()

    header_columns = {cell["col"] for cell in cells_out if cell["row"] == 0}
    if len(header_columns) < max(2, int(round(0.6 * len(kept_anchors) + 0.5))):
        # The first row must look like a header spanning the grid. Without that
        # anchor a run of scattered fragments is not a table.
        if row_count < 5:
            return None

    header = header_cells
    table = {
        "rows": row_count,
        "cols": len(kept_anchors),
        "cells": cells_out,
        "rtl": rtl,
        "header": header,
        "header_logical": list(reversed(header)) if rtl else list(header),
        "row_text": "\n".join(row_texts),
        "column_anchors": [round(value, 1) for value in kept_anchors],
    }
    table["confidence"] = 0.55 if row_count >= 2 else 0.4
    return table


def _table_like_run(rows: list[LineBox], page_width: float) -> dict | None:
    """Return a table if the run really has a consistent cell grid."""
    if len(rows) < 3:
        return None
    table = build_table(rows, page_width)
    if table is None:
        return None
    if table["rows"] < 3:
        return None
    # Prose guard: a block of sentences split by wide gaps is not a table.
    all_cells = [cell for row in rows for cell in _line_cells(row)]
    if all_cells:
        long_cells = sum(1 for cell in all_cells if len(cell.text.split()) >= 5)
        numeric = sum(1 for cell in all_cells if NUMBER_RE.search(cell.text))
        if long_cells / len(all_cells) >= 0.5 and numeric / len(all_cells) < 0.3:
            return None
    return table


# --------------------------------------------------------------------------- geometry helpers
def _merge_mark_only_lines(lines: list[LineBox]) -> list[LineBox]:
    """Fold diacritic/punctuation-only lines into the line above them.

    PDF producers sometimes emit standalone marks (``ّ``, ``,``) as separate
    chunks on their own baseline. They are not independent text blocks and must
    not become one.
    """
    ordered = sorted(lines, key=lambda line: (line.y, line.x))
    merged: list[LineBox] = []
    for line in ordered:
        if not _has_strong_char(line.text) and merged:
            previous = merged[-1]
            previous.text = f"{previous.text} {line.text.strip()}".strip()
            previous.x = min(previous.x, line.x)
            previous.y = min(previous.y, line.y)
            previous.width = max(previous.right, line.right) - previous.x
            previous.height = max(previous.bottom, line.bottom) - previous.y
            continue
        merged.append(line)
    return merged


def _body_height(lines: list[LineBox]) -> float:
    heights = sorted(line.height for line in lines)
    if not heights:
        return 10.0
    median_height = heights[len(heights) // 2]
    typical = [height for height in heights if height <= median_height * 1.35]
    if not typical:
        return max(median_height, 1.0)
    typical.sort()
    return max(typical[len(typical) // 2], 1.0)


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(fraction * (len(ordered) - 1)))))
    return ordered[index]


def _vertical_gutter(
    lines: list[LineBox], page_width: float, protected: set[int] | None = None
) -> float | None:
    """Find a column gutter that splits the region into side-by-side columns.

    The gutter must be a real whitespace corridor, not the gap between two words:
    at least 2 lines must sit fully on each side and almost no line may cross it.
    """
    if len(lines) < 4:
        return None
    threshold = max(page_width * 0.02, 5.0)
    intervals = sorted((line.x, line.right) for line in lines)
    corridors: list[tuple[float, float]] = []
    current_left, current_right = intervals[0]
    for left, right in intervals[1:]:
        if left - current_right > threshold:
            corridors.append((current_right, left))
            current_right = right
        else:
            current_right = max(current_right, right)
    if not corridors:
        return None
    total_height = max(line.bottom for line in lines) - min(line.y for line in lines)
    protected = protected or set()
    table_left = table_right = None
    if protected:
        protected_lines = [line for line in lines if id(line) in protected]
        if protected_lines:
            table_left = min(line.x for line in protected_lines)
            table_right = max(line.right for line in protected_lines)
    best: tuple[float, float, int] | None = None
    for gap_left, gap_right in corridors:
        cut = (gap_left + gap_right) / 2
        if table_left is not None and table_right is not None:
            # Never cut through the horizontal extent of a table run: its cells
            # sit on both sides of the gap without any line crossing it.
            if table_left - 1.0 <= cut <= table_right + 1.0:
                continue
        left_lines = [line for line in lines if line.right <= gap_left + 1.0]
        right_lines = [line for line in lines if line.x >= gap_right - 1.0]
        crossing = len(lines) - len(left_lines) - len(right_lines)
        if len(left_lines) < 2 or len(right_lines) < 2:
            continue
        if crossing > max(1, int(len(lines) * 0.1)):
            continue
        left_span = max(line.bottom for line in left_lines) - min(line.y for line in left_lines)
        right_span = max(line.bottom for line in right_lines) - min(line.y for line in right_lines)
        # Both sides must be tall enough to read as columns, not as two labels,
        # and their vertical extents must be comparable (a sidebar is not a
        # column: it reads after the main column, not beside it).
        if total_height > 0 and (left_span / total_height < 0.5 or right_span / total_height < 0.5):
            continue
        span_ratio = min(left_span, right_span) / max(left_span, right_span, 1.0)
        if span_ratio < 0.4:
            continue
        width = gap_right - gap_left
        if best is None or width > best[0]:
            best = (width, cut, crossing)
    return best[1] if best else None


def _word_gutter(
    lines: list[LineBox], page_width: float, protected: set[int] | None = None
) -> float | None:
    """Find a gutter using word spans instead of line boxes.

    Some PDF producers flatten two columns into one baseline-sharing line. Line
    boxes then falsely look full-width, while individual words never cross the
    column gutter. Requiring both sides to be vertically tall prevents scattered
    labels from being mistaken for columns.
    """
    protected = protected or set()
    spans = [
        (span.x, span.x + span.width, span.y, span.y + span.height)
        for line in lines
        if id(line) not in protected
        for span in line.spans
        if span.width > 0
    ]
    if len(spans) < 6:
        return None
    # A corridor only has to be wider than normal inter-word spacing. Card
    # grids and tight two-column layouts leave narrower gutters than a full
    # page margin, and the union test below rejects ordinary prose.
    threshold = max(page_width * 0.018, 8.0)
    intervals = sorted((left, right) for left, right, _y, _b in spans)
    corridors: list[tuple[float, float]] = []
    current_right = intervals[0][1]
    for left, right in intervals[1:]:
        if left - current_right > threshold:
            corridors.append((current_right, left))
            current_right = right
        else:
            current_right = max(current_right, right)
    if not corridors:
        return None
    total_height = max(bottom for _l, _r, _y, bottom in spans) - min(y for _l, _r, y, _b in spans)
    if total_height <= 0:
        return None
    best: tuple[float, float] | None = None
    for gap_left, gap_right in corridors:
        left_spans = [span for span in spans if span[1] <= gap_left + 1.0]
        right_spans = [span for span in spans if span[0] >= gap_right - 1.0]
        if len(left_spans) < 3 or len(right_spans) < 3:
            continue
        left_height = max(span[3] for span in left_spans) - min(span[2] for span in left_spans)
        right_height = max(span[3] for span in right_spans) - min(span[2] for span in right_spans)
        if left_height / total_height < 0.5 or right_height / total_height < 0.5:
            continue
        if min(left_height, right_height) / max(left_height, right_height, 1.0) < 0.4:
            continue
        width = gap_right - gap_left
        if best is None or width > best[0]:
            best = (width, (gap_left + gap_right) / 2)
    return best[1] if best else None


def _fragment_line(line: LineBox, cut: float) -> tuple[LineBox, LineBox] | None:
    """Split a line into left/right fragments at ``cut`` using word spans."""
    if len(line.spans) < 2:
        return None
    left_spans = [span for span in line.spans if span.x + span.width <= cut]
    right_spans = [span for span in line.spans if span.x >= cut]
    if not left_spans or not right_spans:
        return None
    if len(left_spans) + len(right_spans) != len(line.spans):
        return None

    def build(spans: list[Span], direction: str) -> LineBox:
        ordered = sorted(spans, key=lambda span: span.x if direction != "rtl" else -span.x)
        text = " ".join(span.text.strip() for span in ordered if span.text.strip())
        left = min(span.x for span in spans)
        top = min(span.y for span in spans)
        right = max(span.right for span in spans)
        bottom = max(span.bottom for span in spans)
        return LineBox(
            text=text,
            x=left,
            y=top,
            width=max(right - left, 1.0),
            height=max(bottom - top, 1.0),
            font_size=max(span.font_size for span in spans),
            direction=line.direction,
            spans=spans,
            confidence=line.confidence,
        )

    return build(left_spans, line.direction), build(right_spans, line.direction)


def _line_from_spans(spans: list[Span], template: LineBox) -> LineBox:
    """Build a positioned line from a subset of another line's spans."""
    ordered = sorted(spans, key=lambda span: span.x)
    text = " ".join(span.text.strip() for span in ordered if span.text.strip())
    left = min(span.x for span in spans)
    top = min(span.y for span in spans)
    right = max(span.right for span in spans)
    bottom = max(span.bottom for span in spans)
    return LineBox(
        text=text,
        x=left,
        y=top,
        width=max(right - left, 1.0),
        height=max(bottom - top, 1.0),
        font_size=max(span.font_size for span in spans),
        direction=template.direction,
        spans=list(spans),
        confidence=template.confidence,
    )


def _card_grid(
    lines: list[LineBox], body_height: float
) -> tuple[float, list[float]] | None:
    """Detect a row of side-by-side cards/panels.

    Cards are their own columns but their rounded panels leave no clean
    full-height whitespace corridor, so the XY gutter test cannot see them.
    A row of short labels separated by card-sized gaps is the reliable signal:
    each label starts one card, and the card bodies sit under their labels.

    Returns ``(first_card_y, anchors)`` where ``anchors`` are the left edges of
    the detected card columns.
    """
    gap_threshold = max(2.0 * body_height, 24.0)
    for line in sorted(lines, key=lambda item: item.y):
        spans = sorted(line.spans, key=lambda span: span.x)
        if len(spans) < 3:
            continue
        groups: list[list[Span]] = [[spans[0]]]
        for span in spans[1:]:
            if span.x - groups[-1][-1].right > gap_threshold:
                groups.append([span])
            else:
                groups[-1].append(span)
        if len(groups) < 3:
            continue
        # Each column needs a real label, not a lone symbol or a number from a
        # diagram legend (``× 2  21 °``), which would fake three cards.
        labels = [" ".join(span.text.strip() for span in group) for group in groups]
        if any(len(label) < 6 or sum(char.isalpha() for char in label) < 2 for label in labels):
            continue
        anchors = [min(span.x for span in group) for group in groups]
        return line.y, anchors
    return None


def _columns_from_anchors(
    lines: list[LineBox], anchors: list[float]
) -> list[list[LineBox]]:
    """Assign every line (or line fragment) to its nearest column anchor."""
    columns: list[list[LineBox]] = [[] for _ in anchors]
    for line in lines:
        if not line.spans:
            index = min(
                range(len(anchors)),
                key=lambda i: abs(anchors[i] - line.x),
            )
            columns[index].append(line)
            continue
        buckets: dict[int, list[Span]] = {}
        for span in line.spans:
            index = min(
                range(len(anchors)),
                key=lambda i: abs(anchors[i] - span.x),
            )
            buckets.setdefault(index, []).append(span)
        if len(buckets) == 1:
            columns[next(iter(buckets))].append(line)
            continue
        for index, spans in buckets.items():
            if spans:
                columns[index].append(_line_from_spans(spans, line))
    return columns


def _horizontal_gap(
    lines: list[LineBox], body_height: float, protected: set[int] | None = None
) -> int | None:
    """Return the index after the largest paragraph-sized horizontal gap."""
    ordered = sorted(lines, key=lambda line: (line.y, line.x))
    protected = protected or set()
    table_top = table_bottom = None
    if protected:
        protected_lines = [line for line in lines if id(line) in protected]
        if protected_lines:
            table_top = min(line.y for line in protected_lines)
            table_bottom = max(line.bottom for line in protected_lines)
    best_index = None
    best_gap = 0.0
    for index in range(len(ordered) - 1):
        gap = ordered[index + 1].y - ordered[index].bottom
        if table_top is not None and table_bottom is not None:
            # A gap between two rows of the same table is not a paragraph break.
            if table_top - 1.0 <= ordered[index + 1].y <= table_bottom + 1.0:
                continue
        if gap > best_gap:
            best_gap = gap
            best_index = index
    if best_index is None or best_gap < max(body_height * 1.6, 8.0):
        return None
    return best_index


def _same_table_band(previous: LineBox, current: LineBox) -> bool:
    """Two rows belong to the same table only if their x-ranges overlap."""
    overlap = min(previous.right, current.right) - max(previous.x, current.x)
    return overlap >= 0.5 * max(min(previous.width, current.width), 1.0)


def _row_bands(lines: list[LineBox], body_height: float) -> list[list[LineBox]]:
    """Group lines that share a physical row.

    Table rows are often emitted as several fragments on slightly different
    baselines (a year cell, a label cell, a wrapped description). They must be
    merged into one row *before* table detection, otherwise every row looks like
    a different number of cells and the table is missed entirely.

    Running labels and footer-band lines never merge into a body row: a footer
    that happens to overlap the last table row's baseline would otherwise be
    absorbed into the table.
    """
    ordered = sorted(lines, key=lambda line: (line.y, line.x))
    bands: list[list[LineBox]] = []
    current: list[LineBox] = []
    top = bottom = 0.0
    current_footerish = False

    def footerish(line: LineBox) -> bool:
        # Bare numbers are common table cells ("1890"), so only running
        # captions break a row; page-number lines are excluded later, when the
        # table run itself is detected.
        return _is_running_label(line.text) or _is_footer_text(line.text)

    for line in ordered:
        if not current:
            current = [line]
            top, bottom = line.y, line.bottom
            current_footerish = footerish(line)
            continue
        if footerish(line) or current_footerish:
            bands.append(current)
            current = [line]
            top, bottom = line.y, line.bottom
            current_footerish = footerish(line)
            continue
        overlap = min(bottom, line.bottom) - max(top, line.y)
        smallest = min(bottom - top, line.height, body_height * 2.0)
        if smallest > 0 and overlap >= 0.25 * smallest:
            current.append(line)
            top = min(top, line.y)
            bottom = max(bottom, line.bottom)
        else:
            bands.append(current)
            current = [line]
            top, bottom = line.y, line.bottom
            current_footerish = False
    if current:
        bands.append(current)
    return bands


def _merge_band(members: list[LineBox]) -> LineBox:
    """Merge the fragments of one physical row into a single positioned line."""
    spans = sorted(
        (span for line in members for span in line.spans),
        key=lambda span: span.x,
    )
    if spans:
        text = "   ".join(span.text.strip() for span in spans if span.text.strip())
    else:
        by_x = sorted(members, key=lambda line: line.x)
        text = "   ".join(line.text.strip() for line in by_x if line.text.strip())
    left = min(line.x for line in members)
    top = min(line.y for line in members)
    right = max(line.right for line in members)
    bottom = max(line.bottom for line in members)
    font_size = max(line.font_size for line in members)
    direction = first_strong_direction(text, members[0].direction or "ltr")
    return LineBox(
        text=text,
        x=left,
        y=top,
        width=max(right - left, 1.0),
        height=max(bottom - top, 1.0),
        font_size=font_size,
        direction=direction,
        spans=spans,
        confidence=min(line.confidence for line in members),
    )


def _table_runs_from_bands(
    bands: list[LineBox],
    page_width: float,
    body_height: float,
    page_height: float | None = None,
) -> list[tuple[int, int, dict]]:
    """Find table runs over merged rows; returns ``(start_band, end_band, table)``."""
    runs: list[tuple[int, int, dict]] = []

    def eligible(band: LineBox) -> bool:
        if (
            _is_page_number(band.text)
            or _is_running_label(band.text)
            or _is_footer_text(band.text)
        ):
            return False
        return _is_table_row(band)

    index = 0
    while index < len(bands):
        band = bands[index]
        if eligible(band):
            end = index + 1
            while (
                end < len(bands)
                and eligible(bands[end])
                and bands[end].y - bands[end - 1].bottom <= 2.5 * body_height
                and _same_table_band(bands[end - 1], bands[end])
            ):
                end += 1
            table = _table_like_run(bands[index:end], page_width)
            if table is not None:
                runs.append((index, end, table))
                index = end
                continue
        index += 1
    return runs


def _protected_table_lines(
    lines: list[LineBox],
    body_height: float,
    page_height: float | None = None,
) -> set[int]:
    """Ids of lines that belong to a table run and must not be column-split.

    A table's rows cross column gutters by design; fragmenting them would destroy
    the row/column relationship the table detector relies on.
    """
    bands = _row_bands(lines, body_height)
    merged = [_merge_band(band) for band in bands]
    runs = _table_runs_from_bands(
        merged,
        page_width=max(line.right for line in lines),
        body_height=body_height,
        page_height=page_height,
    )
    protected: set[int] = set()
    for start, end, _table in runs:
        for band in bands[start:end]:
            protected.update(id(line) for line in band)
    return protected


def _xy_cut(
    lines: list[LineBox],
    *,
    page_width: float,
    body_height: float,
    page_rtl: bool,
    protected: set[int] | None = None,
    depth: int = 0,
) -> list[tuple[list[LineBox], int]]:
    """Recursive XY-cut producing regions in reading order.

    Returns ``(region_lines, column_index)`` where ``column_index`` is ``-1`` for
    a region that spans the full width. Columns are ordered by page direction
    here, before any text is joined, so multi-column pages never interleave.
    """
    if len(lines) <= 1 or depth >= 6:
        return [(sorted(lines, key=lambda line: (line.y, line.x)), -1)]

    protected = protected or set()
    region_protected = {id(line) for line in lines if id(line) in protected}
    if not region_protected:
        card = _card_grid(lines, body_height)
        if card is not None:
            card_top, anchors = card
            above = [line for line in lines if line.bottom <= card_top + 2.0]
            card_lines = [line for line in lines if line.bottom > card_top + 2.0]
            if card_lines:
                columns = _columns_from_anchors(card_lines, anchors)
                populated = [column for column in columns if column]
                if len(populated) >= 3 and all(len(column) >= 3 for column in populated):
                    regions: list[tuple[list[LineBox], int]] = []
                    if above:
                        regions.extend(
                            _xy_cut(
                                above,
                                page_width=page_width,
                                body_height=body_height,
                                page_rtl=page_rtl,
                                protected=protected,
                                depth=depth + 1,
                            )
                        )
                    order = range(len(columns) - 1, -1, -1) if page_rtl else range(len(columns))
                    column_index = 0
                    for side in order:
                        if not columns[side]:
                            continue
                        for region_lines, _ in _xy_cut(
                            columns[side],
                            page_width=page_width,
                            body_height=body_height,
                            page_rtl=page_rtl,
                            protected=protected,
                            depth=depth + 1,
                        ):
                            regions.append((region_lines, column_index))
                        column_index += 1
                    if len(regions) > 1:
                        return regions
    cut = _vertical_gutter(lines, page_width, region_protected)
    if cut is None and not region_protected:
        # Word-level gutters are safe when this region holds no table rows: a
        # table elsewhere on the page must not disable column detection here.
        # Splitting a table row into per-column fragments destroys cells.
        cut = _word_gutter(lines, page_width, region_protected)
    if cut is not None:
        left = [line for line in lines if line.right <= cut + 1.0]
        right = [line for line in lines if line.x >= cut - 1.0]
        spanning: list[LineBox] = []
        for line in lines:
            if line in left or line in right:
                continue
            if id(line) in protected:
                spanning.append(line)
                continue
            parts = _fragment_line(line, cut)
            if parts is None:
                spanning.append(line)
                continue
            left_part, right_part = parts
            if left_part.text.strip():
                left.append(left_part)
            if right_part.text.strip():
                right.append(right_part)
        if len(left) < 2 or len(right) < 2:
            return [(sorted(lines, key=lambda line: (line.y, line.x)), -1)]
        preamble: list[LineBox] = []
        postamble: list[LineBox] = []
        if spanning:
            columns_top = min(min(line.y for line in group) for group in (left, right) if group)
            columns_bottom = max(max(line.bottom for line in group) for group in (left, right) if group)
            above = [line for line in spanning if line.bottom <= columns_top + 2.0]
            below = [line for line in spanning if line.y >= columns_bottom - 2.0]
            middle = [line for line in spanning if line not in above and line not in below]
            if middle:
                # A line crossing the gutter in the middle means this is not a
                # clean column layout (likely a table or an overlay).
                return [(sorted(lines, key=lambda line: (line.y, line.x)), -1)]
            preamble, postamble = above, below
        side_regions = []
        for group in (left, right):
            side_regions.append(
                _xy_cut(
                    group,
                    page_width=page_width,
                    body_height=body_height,
                    page_rtl=page_rtl,
                    protected=protected,
                    depth=depth + 1,
                )
            )
        order = [1, 0] if page_rtl else [0, 1]
        regions: list[tuple[list[LineBox], int]] = []
        if preamble:
            regions.extend(
                _xy_cut(
                    preamble,
                    page_width=page_width,
                    body_height=body_height,
                    page_rtl=page_rtl,
                    protected=protected,
                    depth=depth + 1,
                )
            )
        column_index = 0
        for side in order:
            for region_lines, _ in side_regions[side]:
                regions.append((region_lines, column_index))
            column_index += 1
        if postamble:
            regions.extend(
                (region_lines, -1)
                for region_lines, _ in _xy_cut(
                    postamble,
                    page_width=page_width,
                    body_height=body_height,
                    page_rtl=page_rtl,
                    protected=protected,
                    depth=depth + 1,
                )
            )
        return regions

    gap_index = _horizontal_gap(lines, body_height, protected)
    if gap_index is not None:
        ordered = sorted(lines, key=lambda line: (line.y, line.x))
        top = ordered[: gap_index + 1]
        bottom = ordered[gap_index + 1 :]
        return _xy_cut(
            top,
            page_width=page_width,
            body_height=body_height,
            page_rtl=page_rtl,
            protected=protected,
            depth=depth + 1,
        ) + _xy_cut(
            bottom,
            page_width=page_width,
            body_height=body_height,
            page_rtl=page_rtl,
            protected=protected,
            depth=depth + 1,
        )

    return [(sorted(lines, key=lambda line: (line.y, line.x)), -1)]


# --------------------------------------------------------------------------- main builder
def build_layout(
    lines: list[LineBox],
    *,
    page_width: float,
    page_height: float,
    image_count: int = 0,
    source: str = "text",
    base_confidence: float = 0.9,
) -> list[LayoutBlock]:
    """Turn positioned lines into typed blocks in layout-aware reading order."""
    clean = [
        line for line in lines if line.text.strip() and line.width > 0 and line.height > 0
    ]
    if not clean:
        return _figure_only(image_count, page_width, page_height, base_confidence)

    clean = _merge_mark_only_lines(clean)
    clean.sort(key=lambda line: (line.y, line.x))
    body_height = _body_height(clean)
    page_rtl = page_direction(clean) == "rtl"
    protected = _protected_table_lines(clean, body_height, page_height)
    regions = _xy_cut(
        clean,
        page_width=page_width,
        body_height=body_height,
        page_rtl=page_rtl,
        protected=protected,
    )

    blocks: list[LayoutBlock] = []
    for region_lines, column in regions:
        blocks.extend(
            _blocks_from_region(
                region_lines,
                page_width=page_width,
                page_height=page_height,
                body_height=body_height,
                page_rtl=page_rtl,
                column=column,
                source=source,
                base_confidence=base_confidence,
            )
        )

    for order, block in enumerate(blocks):
        block.order = order
    return blocks


def _blocks_from_region(
    region_lines: list[LineBox],
    *,
    page_width: float,
    page_height: float,
    body_height: float,
    page_rtl: bool,
    column: int,
    source: str,
    base_confidence: float,
) -> list[LayoutBlock]:
    lines = sorted(region_lines, key=lambda line: (line.y, line.x))
    blocks: list[LayoutBlock] = []
    consumed = [False] * len(lines)

    def direction_of(text: str) -> str:
        return first_strong_direction(text, "rtl" if page_rtl else "ltr")

    # ---- locate table runs but keep them in page order. Table detection is
    # decided here so numeric rows are never re-classified as footers, yet the
    # blocks are emitted at their true vertical position.
    # Merge fragments that share a physical row before table detection: PDF
    # producers frequently emit one table row as several baseline fragments.
    bands = _row_bands(lines, body_height)
    merged_bands = [_merge_band(band) for band in bands]
    band_spans: list[tuple[int, int]] = []
    cursor = 0
    for band in bands:
        band_spans.append((cursor, cursor + len(band)))
        cursor += len(band)
    table_runs: dict[int, tuple[int, dict]] = {}
    for start_band, end_band, table in _table_runs_from_bands(
        merged_bands, page_width, body_height, page_height
    ):
        start_line = band_spans[start_band][0]
        end_line = band_spans[end_band - 1][1]
        table_runs[start_line] = (end_line, table)

    # ---- remaining lines in top-to-bottom order
    idx = 0
    while idx < len(lines):
        if consumed[idx]:
            idx += 1
            continue
        if idx in table_runs:
            end, table = table_runs[idx]
            run = lines[idx:end]
            left = min(line.x for line in run)
            top = min(line.y for line in run)
            right = max(line.right for line in run)
            bottom = max(line.bottom for line in run)
            blocks.append(
                LayoutBlock(
                    role=ROLE_TABLE,
                    text=table.get("row_text", ""),
                    x=left,
                    y=top,
                    width=max(right - left, 1.0),
                    height=max(bottom - top, 1.0),
                    direction="rtl" if table.get("rtl") else "ltr",
                    column=column,
                    confidence=round(base_confidence * table.get("confidence", 0.5), 3),
                    needs_review=True,
                    table=table,
                    meta={"source": source, "rows": table["rows"], "cols": table["cols"]},
                )
            )
            for offset in range(idx, end):
                consumed[offset] = True
            idx = end
            continue
        line = lines[idx]
        text = line.text.strip()
        direction = direction_of(text)
        top_band = line.y <= page_height * 0.06
        bottom_band = line.bottom >= page_height * 0.90

        if (top_band or bottom_band) and (
            _is_page_number(text) or _is_running_label(text)
        ):
            role = ROLE_PAGE_NUMBER if _is_page_number(text) else ROLE_FOOTER
            blocks.append(
                LayoutBlock(
                    role=role, text=text, x=line.x, y=line.y,
                    width=line.width, height=line.height,
                    direction="ltr" if role == ROLE_PAGE_NUMBER else direction,
                    column=-1, confidence=0.6,
                    meta={"source": source, "band": "bottom"},
                )
            )
            consumed[idx] = True
            idx += 1
            continue

        if bottom_band and line.height <= body_height * 0.95 and len(text) <= 140:
            blocks.append(
                LayoutBlock(
                    role=ROLE_FOOTER, text=text, x=line.x, y=line.y,
                    width=line.width, height=line.height, direction=direction,
                    column=-1, confidence=0.6,
                    meta={"source": source, "band": "bottom"},
                )
            )
            consumed[idx] = True
            idx += 1
            continue

        if top_band and line.height <= body_height * 0.95 and len(text) <= 120:
            blocks.append(
                LayoutBlock(
                    role=ROLE_HEADER, text=text, x=line.x, y=line.y,
                    width=line.width, height=line.height, direction=direction,
                    column=-1, confidence=0.6,
                    meta={"source": source, "band": "top"},
                )
            )
            consumed[idx] = True
            idx += 1
            continue

        if _is_formula(line):
            blocks.append(
                LayoutBlock(
                    role=ROLE_FORMULA, text=text, x=line.x, y=line.y,
                    width=line.width, height=line.height, direction="ltr",
                    column=column, confidence=round(base_confidence * 0.75, 3),
                    meta={"source": source, "formula_score": formula_score(text)},
                )
            )
            consumed[idx] = True
            idx += 1
            continue

        if CAPTION_RE.match(text):
            blocks.append(
                LayoutBlock(
                    role=ROLE_CAPTION, text=text, x=line.x, y=line.y,
                    width=line.width, height=line.height, direction=direction,
                    column=column, confidence=round(base_confidence * 0.7, 3),
                    needs_review=True, meta={"source": source},
                )
            )
            consumed[idx] = True
            idx += 1
            continue

        if _is_bullet(text) and not _is_table_row(line):
            blocks.append(
                LayoutBlock(
                    role=ROLE_LIST_ITEM, text=text, x=line.x, y=line.y,
                    width=line.width, height=line.height, direction=direction,
                    column=column, confidence=round(base_confidence * 0.85, 3),
                    meta={"source": source},
                )
            )
            consumed[idx] = True
            idx += 1
            continue

        if _is_heading_line(line, body_height, idx, lines):
            blocks.append(
                LayoutBlock(
                    role=ROLE_HEADING, text=text, x=line.x, y=line.y,
                    width=line.width, height=line.height, direction=direction,
                    level=_heading_level(text, line, body_height),
                    column=column, confidence=round(base_confidence * 0.85, 3),
                    meta={"source": source},
                )
            )
            consumed[idx] = True
            idx += 1
            continue

        # ---- paragraph: merge following lines that continue the same column
        group = [line]
        consumed[idx] = True
        probe = idx + 1
        while probe < len(lines) and not consumed[probe]:
            previous = group[-1]
            current = lines[probe]
            if _is_table_row(current) or _is_formula(current) or _is_bullet(current.text):
                break
            if _is_page_number(current.text) or CAPTION_RE.match(current.text.strip()):
                break
            if _is_heading_line(current, body_height, probe, lines):
                break
            vertical_gap = current.y - previous.bottom
            horizontal_overlap = min(previous.right, current.right) - max(previous.x, current.x)
            overlap_ratio = horizontal_overlap / max(min(previous.width, current.width), 1.0)
            aligned = abs(current.x - previous.x) <= max(body_height * 1.5, page_width * 0.03)
            if (
                vertical_gap <= max(previous.height, current.height) * 0.9
                and overlap_ratio >= 0.5
                and aligned
                and first_strong_direction(current.text)
                == first_strong_direction(previous.text, first_strong_direction(group[0].text))
            ):
                group.append(current)
                consumed[probe] = True
                probe += 1
            else:
                break
        text = " ".join(part.text.strip() for part in group)
        left = min(part.x for part in group)
        top = min(part.y for part in group)
        right = max(part.right for part in group)
        bottom = max(part.bottom for part in group)
        blocks.append(
            LayoutBlock(
                role=ROLE_PARAGRAPH, text=text, x=left, y=top,
                width=max(right - left, 1.0), height=max(bottom - top, 1.0),
                direction=direction_of(text), column=column,
                confidence=round(base_confidence, 3), meta={"source": source},
            )
        )
        idx = probe

    return blocks


def _figure_only(
    image_count: int, page_width: float, page_height: float, base_confidence: float
) -> list[LayoutBlock]:
    if image_count <= 0:
        return []
    return [
        LayoutBlock(
            role=ROLE_FIGURE, text="", x=0, y=0, width=page_width, height=page_height,
            confidence=0.5, needs_review=True,
            meta={"source": "text", "embedded_images": image_count},
        )
    ]


def _is_heading_line(
    line: LineBox,
    body_height: float,
    index: int,
    lines: list[LineBox],
) -> bool:
    text = line.text.strip()
    words = text.split()
    if not text or len(text) > 140 or len(words) > 20:
        return False
    if _is_table_row(line) or _is_page_number(text) or _is_bullet(text):
        return False
    if HEADING_NUMBER_RE.match(text):
        return True
    if text.endswith(SENTENCE_END):
        return False
    if line.height >= body_height * 1.35:
        following = lines[index + 1] if index + 1 < len(lines) else None
        if following is not None and line.height <= body_height * 2.2:
            gap = following.y - line.bottom
            overlap = min(line.right, following.right) - max(line.x, following.x)
            aligned = overlap / max(min(line.width, following.width), 1.0) >= 0.4
            # A larger first line that the next line continues immediately is an
            # emphasised paragraph opening, not a heading.
            if gap <= body_height * 0.55 and aligned:
                return False
        return True
    # Short standalone line at the start of a region with slightly larger type.
    if index <= 2 and line.height >= body_height * 1.08 and len(words) <= 12:
        following = lines[index + 1] if index + 1 < len(lines) else None
        return following is None or following.height <= line.height * 1.05
    return False


def _heading_level(text: str, line: LineBox, body_height: float) -> int:
    if HEADING_NUMBER_RE.match(text):
        return 1 if text.count(".") <= 1 else 2
    if line.height >= body_height * 1.6:
        return 1
    return 2

# --------------------------------------------------------------------------- word input
def lines_from_words(words: list, *, line_height_hint: float = 12.0) -> list[LineBox]:
    """Group OCR words by Tesseract's own line keys, keeping logical word order.

    Tesseract emits RTL words in logical order (right-to-left x), so the TSV
    sequence is preserved. Coordinates are only used for line/column geometry.
    """
    grouped: dict[tuple, list] = {}
    for word in words:
        key = (
            getattr(word, "page_num", 1),
            getattr(word, "block_num", 0),
            getattr(word, "par_num", 0),
            getattr(word, "line_num", 0),
        )
        grouped.setdefault(key, []).append(word)

    lines: list[LineBox] = []
    for _key, row_words in grouped.items():
        text = " ".join(word.text for word in row_words if word.text.strip()).strip()
        if not text:
            continue
        left = min(word.left for word in row_words)
        top = min(word.top for word in row_words)
        right = max(word.left + word.width for word in row_words)
        height = median([word.height for word in row_words]) or line_height_hint
        spans = [
            Span(
                text=word.text,
                x=float(word.left),
                y=float(word.top),
                width=float(word.width),
                height=float(word.height),
                font_size=float(word.height) * 0.8,
                confidence=float(word.confidence) / 100.0,
            )
            for word in row_words
            if word.text.strip()
        ]
        lines.append(
            LineBox(
                text=text,
                x=float(left),
                y=float(top),
                width=float(max(right - left, 1)),
                height=float(max(height, 1)),
                font_size=float(height) * 0.8,
                direction=first_strong_direction(text),
                spans=spans,
                confidence=round(
                    median([word.confidence for word in row_words]) / 100.0, 3
                ),
            )
        )
    return lines


def layout_to_json(blocks: list[LayoutBlock]) -> dict:
    return {
        "version": "layout-1.1",
        "block_count": len(blocks),
        "direction": dominant_direction(blocks),
        "blocks": [block.to_dict() for block in blocks],
    }


def dominant_direction(blocks: list[LayoutBlock]) -> str:
    rtl = sum(1 for block in blocks if block.direction == "rtl")
    ltr = sum(1 for block in blocks if block.direction == "ltr")
    return "rtl" if rtl > ltr else "ltr"


def normalize_cell_text(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()
