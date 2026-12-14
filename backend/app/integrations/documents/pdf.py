"""PDF text extraction and page rendering.

Licensing note: pypdf (BSD-3) for text, pypdfium2 (Apache-2.0, PDFium BSD-3) for rendering.
PyMuPDF is deliberately not used (AGPL-3.0).
"""

from __future__ import annotations

import io
import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image
from pypdf import PdfReader

from app.integrations.documents.layout import LineBox, Span, first_strong_direction, topdown_point
from app.integrations.documents.text_processing import (
    ARABIC_RE,
    LATIN_RE,
    LIGATURE_CHARS,
    NO_SPACE_AFTER,
    NO_SPACE_BEFORE,
    clean_line,
    normalize_extracted_text,
    visual_order_score,
)


@dataclass(slots=True)
class TextChunk:
    text: str
    x: float
    y: float
    width: float
    height: float
    font_size: float


@dataclass(slots=True)
class PageText:
    page_number: int
    text: str
    chunks: list[TextChunk] = field(default_factory=list)
    image_count: int = 0
    has_vector_text: bool = False
    raw_text: str = ""
    line_count: int = 0
    column_merge_lines: int = 0
    width: float = 0.0
    height: float = 0.0
    # Layout space for sideways pages: text is analysed in a horizontal reading
    # frame, whose size is swapped relative to the rendered display page.
    reading_width: float = 0.0
    reading_height: float = 0.0
    rotation: int = 0
    crop_box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    media_box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    lines: list[LineBox] = field(default_factory=list)


def detect_language(text: str) -> str:
    arabic = len(ARABIC_RE.findall(text))
    latin = len(LATIN_RE.findall(text))
    if arabic == 0 and latin == 0:
        return "unknown"
    if arabic and latin:
        smaller, larger = sorted((arabic, latin))
        if smaller / larger > 0.25:
            return "mixed"
        return "ar" if arabic > latin else "en"
    return "ar" if arabic else "en"


def pdf_page_count(path: Path) -> int:
    with open(path, "rb") as fh:
        return len(PdfReader(fh, strict=False).pages)


def extract_page_texts(path: Path, *, max_pages: int | None = None) -> list[PageText]:
    """Extract text per page with best-effort glyph positions.

    Positions come from the text matrix reported by pypdf; they are approximate but are
    real coordinates from the document, never invented.
    """
    results: list[PageText] = []
    with open(path, "rb") as fh:
        reader = PdfReader(fh, strict=False)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:  # noqa: BLE001
                return []
        total = len(reader.pages)
        limit = min(total, max_pages) if max_pages else total
        for index in range(limit):
            page = reader.pages[index]
            geometry = _page_geometry(page)
            crop = geometry["crop_box"]
            rotation = geometry["rotation"]
            chunks: list[TextChunk] = []

            def visitor(text: str, cm, tm, font_dict, font_size, _chunks=chunks) -> None:  # type: ignore[no-untyped-def]
                if not text or not text.strip():
                    return
                try:
                    device = _mult_matrix(
                        tuple(float(value) for value in tm), tuple(float(value) for value in cm)
                    )
                    x = device[4]
                    y = device[5]
                    # Device-space font size = Tf size × text-matrix scale × CTM
                    # scale. Chromium-produced slides carry the real size in the
                    # text matrix, not in Tf, so both scales are required.
                    scale = math.hypot(device[0], device[1]) or 1.0
                except (TypeError, IndexError, ValueError):
                    x = y = 0.0
                    scale = 1.0
                size = (float(font_size or 0) or 10.0) * scale
                clean = text.replace("\x00", "")
                _chunks.append(
                    TextChunk(
                        text=clean,
                        x=round(x, 2),
                        y=round(y, 2),
                        width=round(max(len(clean) * size * 0.5, 1.0), 2),
                        height=round(size * 1.2, 2),
                        font_size=round(size, 2),
                    )
                )

            try:
                raw = page.extract_text(visitor_text=visitor) or ""
            except Exception:  # noqa: BLE001 - a broken page must not kill the book
                raw = ""
            # CropBox clipping happens in content space so hidden text never
            # enters layout analysis.
            content_chunks = _clip_chunks(chunks, crop)
            if rotation in (90, 270):
                # Sideways pages break y-based line grouping in display space.
                # Group lines while the text is still horizontal, then map the
                # finished line boxes to display space.
                content_lines = _group_chunks_to_line_boxes(
                    content_chunks, topdown=False, page_height=crop[3] - crop[1]
                )
                lines = [_rotate_line_box(line, crop, 0) for line in content_lines]
                reading_width = crop[2] - crop[0]
                reading_height = crop[3] - crop[1]
                raw_lines = _group_chunks_to_lines(
                    content_chunks, normalize=False, topdown=False
                )
                chunks = _topdown_chunks(
                    content_chunks, crop, rotation, geometry["width"], geometry["height"]
                )
            else:
                chunks = _topdown_chunks(
                    content_chunks, crop, rotation, geometry["width"], geometry["height"]
                )
                lines = _group_chunks_to_line_boxes(
                    chunks, topdown=True, page_height=geometry["height"]
                )
                raw_lines = _group_chunks_to_lines(chunks, normalize=False, topdown=True)
                reading_width = geometry["width"]
                reading_height = geometry["height"]
            if chunks:
                raw_text = "\n".join(raw_lines)
                text = _normalize("\n".join(line.text for line in lines))
                line_count = len(lines)
                column_merge_lines = _count_column_merges(chunks)
            else:
                lines = []
                raw_text = raw
                text = _normalize(normalize_extracted_text(raw))
                line_count = len([line for line in raw.splitlines() if line.strip()])
                column_merge_lines = 0
            results.append(
                PageText(
                    page_number=index + 1,
                    text=text,
                    chunks=chunks,
                    image_count=_count_images(page),
                    has_vector_text=bool(text.strip()),
                    raw_text=raw_text,
                    line_count=line_count,
                    column_merge_lines=column_merge_lines,
                    width=geometry["width"],
                    height=geometry["height"],
                    reading_width=reading_width,
                    reading_height=reading_height,
                    rotation=rotation,
                    crop_box=crop,
                    media_box=geometry["media_box"],
                    lines=lines,
                )
            )
    return results


def _page_geometry(page) -> dict:  # type: ignore[no-untyped-def]
    """Resolve MediaBox, CropBox, and /Rotate into a display-space page size."""

    def rect(value, fallback: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        try:
            return (
                float(value.left),
                float(value.bottom),
                float(value.right),
                float(value.top),
            )
        except (AttributeError, TypeError, ValueError):
            return fallback

    media = rect(getattr(page, "mediabox", None), (0.0, 0.0, 612.0, 792.0))
    crop = rect(getattr(page, "cropbox", None), media)
    if crop[2] - crop[0] < 1 or crop[3] - crop[1] < 1:
        crop = media
    try:
        rotation = int(getattr(page, "rotation", 0) or 0) % 360
    except (TypeError, ValueError):
        rotation = 0
    if rotation not in (0, 90, 180, 270):
        rotation = 0
    width = crop[3] - crop[1] if rotation in (90, 270) else crop[2] - crop[0]
    height = crop[2] - crop[0] if rotation in (90, 270) else crop[3] - crop[1]
    return {
        "media_box": media,
        "crop_box": crop,
        "rotation": rotation,
        "width": max(width, 1.0),
        "height": max(height, 1.0),
    }


def _clip_chunks(
    chunks: list[TextChunk], crop: tuple[float, float, float, float]
) -> list[TextChunk]:
    """Drop text drawn entirely outside the CropBox (invisible / hidden text)."""
    clipped: list[TextChunk] = []
    for chunk in chunks:
        outside = (
            chunk.x + chunk.width < crop[0]
            or chunk.x > crop[2]
            or chunk.y + chunk.height < crop[1]
            or chunk.y > crop[3]
        )
        if not outside:
            clipped.append(chunk)
    return clipped


def _rotate_line_box(
    line, crop: tuple[float, float, float, float], rotation: int
):
    """Map a content-space line (bottom-up) to a display-space top-down box.

    Lines are grouped before rotation so that sideways pages keep horizontal
    text runs; only the finished geometry is rotated.
    """
    from app.integrations.documents.layout import LineBox

    def bbox(x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
        corners = [
            topdown_point(x0, y0, crop, rotation),
            topdown_point(x1, y0, crop, rotation),
            topdown_point(x0, y1, crop, rotation),
            topdown_point(x1, y1, crop, rotation),
        ]
        xs = [corner[0] for corner in corners]
        ys = [corner[1] for corner in corners]
        left, top = min(xs), min(ys)
        return left, top, max(max(xs) - left, 1.0), max(max(ys) - top, 1.0)

    spans = []
    for span in line.spans:
        left, top, width, height = bbox(
            span.x, span.y, span.x + span.width, span.y + span.height
        )
        spans.append(
            Span(
                text=span.text,
                x=left,
                y=top,
                width=width,
                height=height,
                font_size=span.font_size,
                confidence=span.confidence,
            )
        )
    if spans:
        left = min(span.x for span in spans)
        top = min(span.y for span in spans)
        width = max(span.x + span.width for span in spans) - left
        height = max(span.y + span.height for span in spans) - top
    else:
        left, top, width, height = bbox(
            line.x, line.y, line.x + line.width, line.y + line.height
        )
    return LineBox(
        text=line.text,
        x=left,
        y=top,
        width=max(width, 1.0),
        height=max(height, 1.0),
        font_size=line.font_size,
        direction=line.direction,
        spans=spans,
        confidence=line.confidence,
    )


def _topdown_chunks(
    chunks: list[TextChunk],
    crop: tuple[float, float, float, float],
    rotation: int,
    page_width: float,
    page_height: float,
) -> list[TextChunk]:
    """Convert bottom-up PDF chunks to top-down display space and clip CropBox.

    Text drawn entirely outside the CropBox is hidden text and is dropped: it is
    never visible on the rendered page, so it must not enter layout analysis.
    """
    converted: list[TextChunk] = []
    for chunk in chunks:
        outside = (
            chunk.x + chunk.width < crop[0]
            or chunk.x > crop[2]
            or chunk.y + chunk.height < crop[1]
            or chunk.y > crop[3]
        )
        if outside:
            continue
        x, baseline_y, _, _ = topdown_point(chunk.x, chunk.y, crop, rotation)
        width, height = chunk.width, chunk.height
        if rotation in (90, 270):
            width, height = chunk.height, chunk.width
        top = baseline_y - height
        if x < -page_width * 0.05 or x > page_width * 1.05:
            continue
        if top < -page_height * 0.05 or top > page_height:
            continue
        converted.append(
            TextChunk(
                text=chunk.text,
                x=round(x, 2),
                y=round(top, 2),
                width=round(max(width, 1.0), 2),
                height=round(max(height, 1.0), 2),
                font_size=chunk.font_size,
            )
        )
    return converted


def _count_column_merges(chunks: list[TextChunk]) -> int:
    """Count lines where two text columns were joined by a wide horizontal gap.

    This is a *source-layout* signal: the PDF actually placed two independent
    runs of text on one visual line. It does not decide that a page is corrupt;
    it feeds the OCR/manual-review routing decision.
    """
    if not chunks:
        return 0
    ordered = sorted(chunks, key=lambda chunk: (-chunk.y, chunk.x))
    groups: list[list[TextChunk]] = []
    for chunk in ordered:
        if not groups:
            groups.append([chunk])
            continue
        reference = groups[-1][0]
        if abs(reference.y - chunk.y) <= max(2.0, reference.font_size * 0.6):
            groups[-1].append(chunk)
        else:
            groups.append([chunk])

    merges = 0
    for group in groups:
        reading = sorted(group, key=lambda chunk: chunk.x)
        for left, right in zip(reading, reading[1:], strict=False):
            if len(left.text.strip()) <= 3 or len(right.text.strip()) <= 3:
                continue
            # Only Arabic lines are evidence of interleaved columns. Multi-column
            # slide decks and justified Latin text legitimately place independent
            # runs far apart, so they must not be routed to OCR.
            if not (ARABIC_RE.search(left.text) or ARABIC_RE.search(right.text)):
                continue
            gap = right.x - (left.x + left.width)
            threshold = 2.5 * max(left.font_size, right.font_size)
            if gap > threshold:
                merges += 1
                break
    return merges


def _mult_matrix(left: tuple[float, ...], right: tuple[float, ...]) -> tuple[float, ...]:
    """Multiply two PDF affine matrices in pypdf's (a, b, c, d, e, f) convention."""
    a1, b1, c1, d1, e1, f1 = left
    a2, b2, c2, d2, e2, f2 = right
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
        e1 * a2 + f1 * c2 + e2,
        e1 * b2 + f1 * d2 + f2,
    )


def _count_images(page) -> int:  # type: ignore[no-untyped-def]
    try:
        return len(list(page.images))
    except Exception:  # noqa: BLE001
        return 0


def _page_flags(chunks: list[TextChunk]) -> tuple[bool, bool | None]:
    arabic_total = sum(len(ARABIC_RE.findall(chunk.text)) for chunk in chunks)
    latin_total = sum(len(LATIN_RE.findall(chunk.text)) for chunk in chunks)
    page_is_rtl = arabic_total > 0 and arabic_total >= latin_total
    # Producers that store visual-order Arabic usually do so for the whole page.
    # Deciding once per page repairs one-word chunks that carry too little
    # joining-form evidence on their own.
    visual_words, logical_words = visual_order_score(" ".join(chunk.text for chunk in chunks))
    page_visual: bool | None = True if visual_words > logical_words else None
    return page_is_rtl, page_visual


def _group_chunks_by_line(chunks: list[TextChunk], *, topdown: bool) -> list[list[TextChunk]]:
    ordered = sorted(chunks, key=lambda chunk: (chunk.y if topdown else -chunk.y, chunk.x))
    groups: list[list[TextChunk]] = []
    for chunk in ordered:
        if not groups:
            groups.append([chunk])
            continue
        reference = groups[-1][0]
        if abs(reference.y - chunk.y) <= max(2.0, reference.font_size * 0.6):
            groups[-1].append(chunk)
        else:
            groups.append([chunk])
    return groups


def _line_is_rtl(group: list[TextChunk], page_is_rtl: bool) -> bool:
    raw_join = " ".join(chunk.text for chunk in group)
    arabic = len(ARABIC_RE.findall(raw_join))
    latin = len(LATIN_RE.findall(raw_join))
    # A line's direction follows its leading (rightmost) *strong-direction*
    # chunk. Numbers and punctuation are direction-neutral; skipping them
    # makes lines such as "1.1 التعرض Exposure" read right-to-left.
    leading = max(
        (chunk for chunk in group if ARABIC_RE.search(chunk.text) or LATIN_RE.search(chunk.text)),
        key=lambda chunk: chunk.x,
        default=None,
    )
    rtl = False
    if arabic and leading is not None:
        if ARABIC_RE.search(leading.text):
            rtl = True
        elif page_is_rtl or arabic >= latin:
            rtl = True
    if not rtl and len(group) > 1:
        # In a right-to-left paragraph, terminal punctuation sits at the
        # visual left of the line. A punctuation-only leading chunk is
        # therefore proof that this (possibly Latin) line reads RTL.
        edge = min(group, key=lambda chunk: chunk.x)
        edge_text = edge.text.strip()
        if edge_text and edge_text[0] in NO_SPACE_BEFORE and edge is not leading:
            rtl = True
    return rtl


def _render_line(
    group: list[TextChunk],
    *,
    rtl: bool,
    page_visual: bool | None,
    normalize: bool,
) -> str:
    if rtl:
        reading = sorted(group, key=lambda chunk: (-chunk.x, -chunk.width))
    else:
        reading = sorted(group, key=lambda chunk: (chunk.x, chunk.width))

    parts = [chunk for chunk in reading if chunk.text.strip()]
    if not parts:
        return ""
    raw_texts = [chunk.text.strip() for chunk in parts]
    texts = (
        [normalize_extracted_text(chunk.text, visual=page_visual).strip() for chunk in parts]
        if normalize
        else list(raw_texts)
    )
    line = texts[0]
    previous = parts[0]
    previous_text = line
    for index, (chunk, text) in enumerate(zip(parts[1:], texts[1:], strict=False), start=1):
        if not text:
            continue
        raw_previous = raw_texts[index - 1]
        raw_current = raw_texts[index]
        if rtl:
            gap = previous.x - (chunk.x + chunk.width)
        else:
            gap = chunk.x - (previous.x + previous.width)
        word_gap = gap > 0.35 * max(previous.font_size, chunk.font_size)
        ligature_join = (
            raw_previous in LIGATURE_CHARS or raw_current in LIGATURE_CHARS
        ) and not word_gap
        if (
            ligature_join
            or text[0] in NO_SPACE_BEFORE
            or previous_text[-1:] in NO_SPACE_AFTER
            or unicodedata.combining(text[0])
        ):
            separator = ""
        else:
            threshold = 2.5 * max(previous.font_size, chunk.font_size)
            separator = "   " if gap > threshold else " "
        line += separator + text
        previous = chunk
        previous_text = text
    return clean_line(line)


def _group_chunks_to_lines(
    chunks: list[TextChunk], *, normalize: bool = True, topdown: bool = False
) -> list[str]:
    """Assemble chunks into reading-order lines using positioned chunks.

    Coordinates are top-down when ``topdown`` is true (production path) and
    bottom-up otherwise (legacy/test path). Lines are grouped across the page
    axis, then ordered right-to-left for Arabic lines and left-to-right
    otherwise.
    """
    if not chunks:
        return []
    page_is_rtl, page_visual = _page_flags(chunks)
    lines: list[str] = []
    for group in _group_chunks_by_line(chunks, topdown=topdown):
        rtl = _line_is_rtl(group, page_is_rtl)
        line = _render_line(group, rtl=rtl, page_visual=page_visual, normalize=normalize)
        if line:
            lines.append(line)
    return lines


def _group_chunks_to_line_boxes(
    chunks: list[TextChunk],
    *,
    topdown: bool = True,
    page_height: float = 0.0,
) -> list[LineBox]:
    """Same grouping as :func:`_group_chunks_to_lines`, with geometry attached."""
    if not chunks:
        return []
    page_is_rtl, page_visual = _page_flags(chunks)
    boxes: list[LineBox] = []
    for group in _group_chunks_by_line(chunks, topdown=topdown):
        rtl = _line_is_rtl(group, page_is_rtl)
        text = _render_line(group, rtl=rtl, page_visual=page_visual, normalize=True)
        if not text:
            continue
        top = min(chunk.y for chunk in group)
        left = min(chunk.x for chunk in group)
        right = max(chunk.x + chunk.width for chunk in group)
        bottom = max(chunk.y + chunk.height for chunk in group)
        if not topdown and page_height:
            top, bottom = page_height - bottom, page_height - top
        spans = [
            Span(
                text=chunk.text,
                x=chunk.x,
                y=chunk.y,
                width=chunk.width,
                height=chunk.height,
                font_size=chunk.font_size,
            )
            for chunk in sorted(group, key=lambda chunk: chunk.x)
            if chunk.text.strip()
        ]
        boxes.append(
            LineBox(
                text=text,
                x=left,
                y=top,
                width=max(right - left, 1.0),
                height=max(bottom - top, 1.0),
                font_size=max((chunk.font_size for chunk in group), default=10.0),
                direction="rtl" if rtl else first_strong_direction(text),
                spans=spans,
            )
        )
    return boxes


def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def render_page_to_png(path: Path, page_number: int, dpi: int = 140) -> tuple[bytes, int, int]:
    """Render a 1-based page number to PNG bytes at the requested DPI."""
    pdf = pdfium.PdfDocument(str(path))
    try:
        if page_number < 1 or page_number > len(pdf):
            raise IndexError("page out of range")
        page = pdf[page_number - 1]
        scale = dpi / 72.0
        bitmap = page.render(scale=scale)
        image = bitmap.to_pil().convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue(), image.width, image.height
    finally:
        pdf.close()


def make_thumbnail(png_bytes: bytes, max_width: int = 420) -> bytes:
    with Image.open(io.BytesIO(png_bytes)) as img:
        if img.width <= max_width:
            out = img.convert("RGB")
        else:
            ratio = max_width / img.width
            out = img.convert("RGB").resize(
                (max_width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS
            )
        buffer = io.BytesIO()
        out.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()


def render_and_store(
    storage,
    bucket: str,
    source_path: Path,
    page_number: int,
    dpi: int,
) -> tuple[str, str, int, int]:
    png, width, height = render_page_to_png(source_path, page_number, dpi=dpi)
    rel, _, _ = storage.save_bytes(bucket, png, "png")
    thumb_rel = ""
    if page_number <= 60:
        thumb_rel, _, _ = storage.save_bytes(bucket, make_thumbnail(png), "png")
    return rel, thumb_rel, width, height
