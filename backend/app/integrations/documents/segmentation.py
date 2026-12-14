from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from app.integrations.documents.layout import (
    ROLE_FIGURE,
    ROLE_TABLE,
    LayoutBlock,
    dominant_direction,
)
from app.integrations.documents.pdf import ARABIC_RE, TextChunk, detect_language

HEADING_NUMBER_RE = re.compile(
    r"^(\d{1,3}(\.\d{1,3})*[\.\)\-:]?\s+|chapter\s+|فصل\s+|الباب\s+|الوحدة\s+|الدرس\s+|مبحث\s+)",
    re.IGNORECASE,
)
SENTENCE_END = (".", "؟", "?", "!", ":", "؛", ";")
TABLE_GAP_RE = re.compile(r"\S {2,}\S")
BULLET_RE = re.compile(r"^([•●▪◦‣\-–—*]|\d{1,2}[\.\)]|[أ-ي][\.\)])\s+")
NUMBER_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?%?")

FOOTER_RE = re.compile(
    r"^(?:page|p\.?)\s*\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?$"
    r"|^\d{1,4}\s*(?:of|/)\s*\d{1,4}$"
    r"|^(?:صفحة|الصفحة)\s*[\d٠-٩]+(?:\s*(?:من|/)\s*[\d٠-٩]+)?$"
    r"|^[\d٠-٩]+\s*(?:من|/)\s*[\d٠-٩]+$"
    r"|^[\d٠-٩]+\s*(?:صفحة|الصفحة)$",
    re.IGNORECASE,
)
RUNNING_HEADER_RE = re.compile(r"^\s*\d{1,3}\s*/\s*\d{1,3}\b")


@dataclass(slots=True)
class BlockDraft:
    block_type: str
    text: str
    order_index: int
    bbox: str = ""
    confidence: float = 0.9
    data: dict = field(default_factory=dict)
    language: str = "unknown"
    needs_review: bool = False


def _bbox(chunks: list[TextChunk]) -> str:
    if not chunks:
        return ""
    left = min(c.x for c in chunks)
    top = min(c.y for c in chunks)
    right = max(c.x + c.width for c in chunks)
    bottom = max(c.y + c.height for c in chunks)
    return f"{left:.1f},{top:.1f},{max(right - left, 1):.1f},{max(bottom - top, 1):.1f}"


def _is_running_header_footer(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    if FOOTER_RE.match(stripped) or RUNNING_HEADER_RE.match(stripped):
        return True
    # "Page 4" / "صفحة 4" embedded at the start of a line.
    return bool(re.match(r"^(?:page|صفحة|الصفحة)\s*[\d٠-٩]+", stripped, re.IGNORECASE))


def _is_table_row(line: str) -> bool:
    if TABLE_GAP_RE.search(line) and len(line) > 20:
        return True
    tokens = line.split()
    if len(tokens) < 3:
        return False
    numeric = sum(1 for token in tokens if NUMBER_RE.fullmatch(token))
    return numeric >= 3 and numeric / len(tokens) >= 0.5


def _is_numbered_list_item(line: str) -> bool:
    """Reject ``1. Full sentence`` list items without rejecting ``1.1 Lesson``."""
    match = re.match(r"^(\d{1,2})[\.\)]\s+(\S.*)$", line.strip())
    if not match:
        return False
    if re.match(r"^\d{1,2}\.\d", line.strip()):
        return False
    body = match.group(2).strip()
    if re.search(r"\s\d{1,2}[\.\)]\s", body):
        return True
    if body.endswith(SENTENCE_END):
        return True
    if len(body.split()) > 9:
        return True
    return body[:1].islower()


def _is_corrupt_line(line: str) -> bool:
    """Reject structure candidates made of control/private-use or shattered glyphs."""
    stripped = line.strip()
    if not stripped:
        return True
    for char in stripped:
        if not char.isspace() and unicodedata.category(char) in {"Cc", "Co", "Cs", "Cn"}:
            return True
    tokens = stripped.split()
    if len(tokens) >= 3:
        single_letter = sum(1 for token in tokens if len(token) == 1 and token.isalpha())
        if single_letter / len(tokens) > 0.5:
            return True
    arabic_tokens = [token for token in tokens if ARABIC_RE.search(token)]
    if arabic_tokens:
        single_arabic = sum(
            1 for token in arabic_tokens if len(token) == 1 and ARABIC_RE.fullmatch(token)
        )
        if single_arabic / len(arabic_tokens) > 0.6:
            return True
    return False


def _is_heading(line: str, *, prev: str | None, next_line: str | None) -> bool:
    stripped = line.strip()
    if not stripped or len(stripped) > 110:
        return False
    if (
        _is_running_header_footer(stripped)
        or _is_table_row(stripped)
        or _is_numbered_list_item(stripped)
        or _is_corrupt_line(stripped)
    ):
        return False
    words = stripped.split()
    if len(words) > 14:
        return False
    if HEADING_NUMBER_RE.match(stripped):
        return True
    # Short standalone line that is not a sentence continuation.
    if stripped.endswith(SENTENCE_END):
        return False
    if len(stripped) <= 60 and (prev is None or prev.strip().endswith(SENTENCE_END)):
        if next_line and next_line.strip() and not BULLET_RE.match(next_line.strip()):
            return True
    return False


def _is_table_line(line: str) -> bool:
    return _is_table_row(line)


def blocks_from_layout(
    layout_blocks: list[LayoutBlock],
    *,
    page_number: int,
    extraction_method: str = "text",
    base_confidence: float = 0.9,
) -> list[BlockDraft]:
    """Convert spatial layout blocks into storable content blocks.

    The layout engine has already decided role, order, direction, and geometry.
    This function only adapts the representation; it never reorders text.
    """
    drafts: list[BlockDraft] = []
    page_direction = dominant_direction(layout_blocks)
    for block in layout_blocks:
        text = (block.text or "").strip()
        if block.role == ROLE_FIGURE:
            drafts.append(
                BlockDraft(
                    block_type=ROLE_FIGURE,
                    text="",
                    order_index=block.order,
                    bbox=block.bbox(),
                    confidence=min(max(block.confidence, 0.05), 0.99),
                    data={
                        "page": page_number,
                        "layout_role": block.role,
                        "direction": page_direction,
                        "embedded_images": block.meta.get("embedded_images", 0),
                        "note": "Figure image is available on the original page",
                    },
                    language="unknown",
                    needs_review=True,
                )
            )
            continue
        if not text:
            continue
        confidence = block.confidence
        if extraction_method != "text":
            confidence = confidence * 0.85
        data: dict = {
            "page": page_number,
            "layout_role": block.role,
            "direction": block.direction,
            "column": block.column,
            "level": block.level,
            "bbox": block.bbox(),
            "layout_version": "layout-1.0",
        }
        if block.table:
            data["table"] = block.table
        needs_review = block.needs_review or block.role == ROLE_TABLE
        drafts.append(
            BlockDraft(
                block_type=block.role,
                text=text,
                order_index=block.order,
                bbox=block.bbox(),
                confidence=round(min(max(confidence, 0.05), 0.99), 3),
                data=data,
                language=detect_language(text),
                needs_review=needs_review,
            )
        )
    # Re-index densely: skipping empty figure blocks would otherwise leave gaps.
    for order, draft in enumerate(drafts):
        draft.order_index = order
    return drafts


def segment_page_text(
    text: str,
    *,
    page_number: int,
    chunks: list[TextChunk] | None = None,
    image_count: int = 0,
    extraction_method: str = "text",
    base_confidence: float = 0.9,
    min_heading_font: float = 0.0,
) -> list[BlockDraft]:
    """Split page text into typed blocks with reading order.

    Heuristic and honest: tables are detected by wide column gaps, headings by numbering,
    length and typography, figures by embedded image count. Confidence reflects the method.
    """
    lines = [ln for ln in text.split("\n")]
    blocks: list[BlockDraft] = []
    order = 0
    paragraph: list[str] = []
    prev_line: str | None = None
    line_chunks: dict[str, list[TextChunk]] = {}
    if chunks:
        for chunk in chunks:
            key = chunk.text.strip()
            if key:
                line_chunks.setdefault(key, []).append(chunk)

    def flush_paragraph() -> None:
        nonlocal paragraph, order
        if not paragraph:
            return
        body = " ".join(part.strip() for part in paragraph if part.strip()).strip()
        paragraph = []
        if not body:
            return
        confidence = base_confidence if extraction_method == "text" else base_confidence * 0.85
        blocks.append(
            BlockDraft(
                block_type="paragraph",
                text=body,
                order_index=order,
                confidence=round(min(max(confidence, 0.05), 0.99), 3),
                data={"page": page_number},
                language=detect_language(body),
                needs_review=extraction_method != "text" and confidence < 0.6,
            )
        )
        order += 1

    for idx, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            flush_paragraph()
            prev_line = None
            continue

        next_line = lines[idx + 1].strip() if idx + 1 < len(lines) else None

        if _is_table_line(line):
            flush_paragraph()
            if blocks and blocks[-1].block_type == "table":
                blocks[-1].text = f"{blocks[-1].text}\n{line}"
            else:
                blocks.append(
                    BlockDraft(
                        block_type="table",
                        text=line,
                        order_index=order,
                        confidence=round(base_confidence * 0.6, 3),
                        data={"page": page_number, "note": "heuristic_column_detection"},
                        language=detect_language(line),
                        needs_review=True,
                    )
                )
                order += 1
            prev_line = line
            continue

        if _is_heading(line, prev=prev_line, next_line=next_line):
            flush_paragraph()
            level = 1 if HEADING_NUMBER_RE.match(line) and line.count(".") <= 1 else 2
            blocks.append(
                BlockDraft(
                    block_type="heading",
                    text=line,
                    order_index=order,
                    bbox=_bbox(line_chunks.get(line, [])),
                    confidence=round(base_confidence * 0.85, 3),
                    data={"page": page_number, "level": level},
                    language=detect_language(line),
                )
            )
            order += 1
            prev_line = line
            continue

        if BULLET_RE.match(line):
            flush_paragraph()
            blocks.append(
                BlockDraft(
                    block_type="list_item",
                    text=line,
                    order_index=order,
                    bbox=_bbox(line_chunks.get(line, [])),
                    confidence=round(base_confidence * 0.9, 3),
                    data={"page": page_number},
                    language=detect_language(line),
                )
            )
            order += 1
            prev_line = line
            continue

        paragraph.append(line)
        prev_line = line

    flush_paragraph()

    if image_count > 0:
        blocks.append(
            BlockDraft(
                block_type="figure",
                text="",
                order_index=order,
                confidence=0.5,
                data={"page": page_number, "embedded_images": image_count,
                      "note": "Figure image is available on the original page"},
                language="unknown",
                needs_review=True,
            )
        )
    return blocks


def _structure_heading_level(line: str) -> int | None:
    """Classify a line as a chapter (1) or lesson (2) heading, else None."""
    stripped = line.strip()
    if not stripped or len(stripped) > 90 or len(stripped.split()) > 12:
        return None
    if (
        _is_running_header_footer(stripped)
        or _is_table_row(stripped)
        or _is_numbered_list_item(stripped)
        or _is_corrupt_line(stripped)
    ):
        return None
    if not HEADING_NUMBER_RE.match(stripped):
        return None
    if re.match(r"^(\d{1,2}[\.\)]\s|chapter\s+|فصل\s+|الباب\s+|الوحدة\s+)", stripped, re.IGNORECASE):
        return 1
    return 2


def detect_structure(pages: list[tuple[int, str]]) -> list[dict]:
    """Build chapter/lesson candidates from heading blocks across pages.

    Returns a list of ``{"title", "start_page", "end_page", "lessons": [...]}``.
    Never invents titles: if no headings are found, the book becomes one untitled section
    spanning all pages so generation can still cite exact pages.
    """
    headings: list[tuple[int, str, int]] = []
    for page_number, text in pages:
        for line in text.split("\n"):
            level = _structure_heading_level(line)
            if level is not None:
                headings.append((page_number, line.strip(), level))

    last_page = max((p for p, _ in pages), default=1)
    if not headings:
        return [
            {
                "title": "Full document",
                "start_page": 1,
                "end_page": last_page,
                "lessons": [],
            }
        ]

    chapters: list[dict] = []
    for page_number, title, level in headings:
        if level == 1 or not chapters:
            if chapters:
                chapters[-1]["end_page"] = max(chapters[-1]["start_page"], page_number - 1)
            chapters.append({"title": title, "start_page": page_number, "lessons": []})
        else:
            chapters[-1]["lessons"].append({"title": title, "start_page": page_number})
    chapters[-1]["end_page"] = last_page
    for chapter in chapters:
        lessons = chapter["lessons"]
        for idx, lesson in enumerate(lessons):
            next_start = lessons[idx + 1]["start_page"] if idx + 1 < len(lessons) else chapter["end_page"] + 1
            lesson["end_page"] = max(lesson["start_page"], next_start - 1)
    return chapters
