"""PPTX export with real RTL support.

python-pptx (MIT) has no first-class RTL API, so we post-process paragraph properties:
``<a:pPr rtl="1" algn="r">`` plus a complex-script typeface (``<a:cs>``). Both are valid
DrawingML and are what PowerPoint itself writes for Arabic paragraphs.
"""

from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path

from lxml import etree
from pptx import Presentation as PptxPresentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

from app.integrations.presentations.themes import Theme, get_theme, theme_fonts
from app.schemas.presentations import DeckModel, SlideElement, SlideModel

SLIDE_W = Emu(12192000)  # 16:9, 13.333in
SLIDE_H = Emu(6858000)


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#"))


def _apply_rtl(paragraph, *, rtl: bool) -> None:
    pPr = paragraph._p.get_or_add_pPr()  # noqa: N806
    pPr.set("rtl", "1" if rtl else "0")
    pPr.set("algn", "r" if rtl else "l")


def _set_run_font(run, *, font: str, size: int, color: str, bold: bool = False) -> None:
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = _rgb(color)
    rPr = run._r.get_or_add_rPr()  # noqa: N806
    for tag in ("a:cs", "a:ea"):
        existing = rPr.find(qn(tag))
        if existing is not None:
            rPr.remove(existing)
    cs = etree.SubElement(rPr, qn("a:cs"))
    cs.set("typeface", font)


def _add_textbox(slide, element: SlideElement, *, theme: Theme, rtl: bool, font: str,
                 size: int, color: str, bold: bool = False, align: str = "start"):
    box = slide.shapes.add_textbox(
        Emu(int(SLIDE_W * element.x / 100)),
        Emu(int(SLIDE_H * element.y / 100)),
        Emu(int(SLIDE_W * element.w / 100)),
        Emu(max(int(SLIDE_H * element.h / 100), Emu(Pt(size * 2)))),
    )
    frame = box.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.TOP
    lines = element.items if element.type == "bullets" and element.items else [element.text]
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.level = 0
        paragraph.space_after = Pt(8)
        run = paragraph.add_run()
        run.text = line
        _set_run_font(run, font=font, size=size, color=color, bold=bold)
        _apply_rtl(paragraph, rtl=rtl)
        if align == "center":
            paragraph.alignment = PP_ALIGN.CENTER
        elif align == "end":
            paragraph.alignment = PP_ALIGN.RIGHT if rtl else PP_ALIGN.LEFT
        else:
            paragraph.alignment = PP_ALIGN.RIGHT if rtl else PP_ALIGN.LEFT
    return box


def _add_table(slide, element: SlideElement, *, theme: Theme, font: str, size: int, rtl: bool):
    table_data = element.table
    if table_data is None or not table_data.rows:
        return None
    rows = len(table_data.rows) + (1 if table_data.headers else 0)
    cols = max(len(table_data.headers), max((len(r) for r in table_data.rows), default=1), 1)
    shape = slide.shapes.add_table(
        rows,
        cols,
        Emu(int(SLIDE_W * element.x / 100)),
        Emu(int(SLIDE_H * element.y / 100)),
        Emu(int(SLIDE_W * element.w / 100)),
        Emu(int(SLIDE_H * max(element.h, 30) / 100)),
    )
    table = shape.table
    row_index = 0
    if table_data.headers:
        for col, value in enumerate(table_data.headers[:cols]):
            cell = table.cell(0, col)
            cell.text = value
            for paragraph in cell.text_frame.paragraphs:
                _apply_rtl(paragraph, rtl=rtl)
                for run in paragraph.runs:
                    _set_run_font(run, font=font, size=size - 2, color=theme.background, bold=True)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(theme.accent)
        row_index = 1
    for row_values in table_data.rows[: rows - row_index]:
        for col in range(cols):
            value = row_values[col] if col < len(row_values) else ""
            cell = table.cell(row_index, col)
            cell.text = value
            for paragraph in cell.text_frame.paragraphs:
                _apply_rtl(paragraph, rtl=rtl)
                for run in paragraph.runs:
                    _set_run_font(run, font=font, size=size - 2, color=theme.text)
        row_index += 1
    return shape


def _blank_slide(prs, theme: Theme):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    background = slide.background.fill
    background.solid()
    background.fore_color.rgb = _rgb(theme.background)
    return slide


def _render_slide(prs, slide_model: SlideModel, deck: DeckModel, theme: Theme) -> None:
    rtl = deck.language == "ar"
    title_font, body_font = theme_fonts(theme, deck.language)
    slide = _blank_slide(prs, theme)

    # Accent rule / section block
    if slide_model.layout in {"title", "section"}:
        bar = slide.shapes.add_shape(1, Emu(0), Emu(int(SLIDE_H * 0.12)),
                                     Emu(int(SLIDE_W * 0.04)), Emu(int(SLIDE_H * 0.76)))
        bar.fill.solid()
        bar.fill.fore_color.rgb = _rgb(theme.accent)
        bar.line.fill.background()
    else:
        bar = slide.shapes.add_shape(1, Emu(0), Emu(0), Emu(SLIDE_W), Emu(Pt(6)))
        bar.fill.solid()
        bar.fill.fore_color.rgb = _rgb(theme.accent)
        bar.line.fill.background()

    if slide_model.layout not in {"title", "section"} and slide_model.title:
        _add_textbox(
            slide,
            SlideElement(
                id="title",
                type="heading",
                text=slide_model.title,
                x=6,
                y=6,
                w=88,
                h=14,
            ),
            theme=theme,
            rtl=rtl,
            font=title_font,
            size=theme.title_size - 6,
            color=theme.text,
            bold=True,
        )

    for element in slide_model.elements:
        if slide_model.layout in {"title", "section"} and element.type == "heading":
            _add_textbox(
                slide, element, theme=theme, rtl=rtl, font=title_font,
                size=theme.title_size + 6, color=theme.text, bold=True, align="center",
            )
            continue
        if element.type == "heading":
            _add_textbox(
                slide, element, theme=theme, rtl=rtl, font=title_font,
                size=theme.title_size - 7, color=theme.accent, bold=True,
            )
        elif element.type == "table":
            _add_table(slide, element, theme=theme, font=body_font, size=theme.body_size, rtl=rtl)
        elif element.type == "caption":
            _add_textbox(
                slide, element, theme=theme, rtl=rtl, font=body_font,
                size=max(theme.body_size - 6, 11), color=theme.muted, align="center",
            )
        elif element.type == "quote":
            _add_textbox(
                slide, element, theme=theme, rtl=rtl, font=body_font,
                size=theme.body_size, color=theme.text, align="center",
            )
        else:
            _add_textbox(
                slide, element, theme=theme, rtl=rtl, font=body_font,
                size=theme.body_size, color=theme.text,
            )

    if slide_model.notes:
        slide.notes_slide.notes_text_frame.text = slide_model.notes

    # Page citations in the footer, only when the slide actually has sources.
    if slide_model.sources:
        pages = sorted({src.page_number for src in slide_model.sources})
        label = ("المصدر: ص " if rtl else "Source: p. ") + ", ".join(str(p) for p in pages)
        _add_textbox(
            slide,
            SlideElement(id="cite", type="caption", text=label, x=6, y=90, w=88, h=8),
            theme=theme,
            rtl=rtl,
            font=body_font,
            size=10,
            color=theme.muted,
        )


def _add_title_slide(prs, deck: DeckModel, theme: Theme) -> None:
    rtl = deck.language == "ar"
    title_font, body_font = theme_fonts(theme, deck.language)
    slide = _blank_slide(prs, theme)
    band = slide.shapes.add_shape(1, Emu(0), Emu(0), Emu(SLIDE_W), Emu(int(SLIDE_H * 0.55)))
    band.fill.solid()
    band.fill.fore_color.rgb = _rgb(theme.accent_soft)
    band.line.fill.background()

    _add_textbox(
        slide,
        SlideElement(id="t", type="heading", text=deck.title, x=8, y=22, w=84, h=20),
        theme=theme, rtl=rtl, font=title_font, size=theme.title_size + 8,
        color=theme.text, bold=True, align="center",
    )
    if deck.subtitle:
        _add_textbox(
            slide,
            SlideElement(id="s", type="text", text=deck.subtitle, x=10, y=42, w=80, h=10),
            theme=theme, rtl=rtl, font=body_font, size=theme.body_size + 2,
            color=theme.muted, align="center",
        )
    meta = " — ".join(part for part in [deck.professor_name, deck.university_name] if part)
    if meta:
        _add_textbox(
            slide,
            SlideElement(id="m", type="caption", text=meta, x=10, y=62, w=80, h=8),
            theme=theme, rtl=rtl, font=body_font, size=theme.body_size - 4,
            color=theme.text, align="center",
        )


def export_deck(deck: DeckModel, *, output_path: Path) -> Path:
    theme = get_theme(deck.theme)
    prs = PptxPresentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    _add_title_slide(prs, deck, theme)
    for slide_model in deck.slides:
        if slide_model.is_title_slide or slide_model.layout == "title":
            continue
        _render_slide(prs, slide_model, deck, theme)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    return output_path


def deck_from_slides(deck: DeckModel) -> DeckModel:
    """Normalise ordering before export."""
    for index, slide in enumerate(deck.slides):
        slide.order_index = index
    return deck


def pptx_bytes(deck: DeckModel) -> bytes:
    buffer = io.BytesIO()
    theme = get_theme(deck.theme)
    prs = PptxPresentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    _add_title_slide(prs, deck, theme)
    for slide_model in deck.slides:
        if slide_model.is_title_slide or slide_model.layout == "title":
            continue
        _render_slide(prs, slide_model, deck, theme)
    prs.save(buffer)
    return buffer.getvalue()


def export_filename(title: str) -> str:
    safe = "".join(ch for ch in title if ch.isalnum() or ch in " -_").strip() or "presentation"
    return f"{safe[:80]}-{datetime.now().strftime('%Y%m%d')}.pptx"
