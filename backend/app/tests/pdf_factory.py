"""Tiny dependency-free PDF writer used only by tests to create real, parseable PDFs."""

from __future__ import annotations

Box = tuple[float, float, float, float]


def _escape(text: str) -> str:
    text = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
    return text.encode("ascii", errors="replace").decode("ascii")


def _box(box: Box) -> str:
    return "[{} {} {} {}]".format(*(round(value, 2) for value in box))


def make_pdf(
    pages: list[list[str]],
    *,
    font_size: int = 12,
    flipped_y: bool = False,
    rotation: int = 0,
    media_box: Box = (0.0, 0.0, 612.0, 792.0),
    crop_box: Box | None = None,
    start_x: float = 72.0,
    start_y: float = 760.0,
    line_spacing: float = 14.0,
    hidden_lines: list[tuple[str, float, float]] | None = None,
) -> bytes:
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    pages_id = 2
    font_id = 3
    add(b"<< /Type /Catalog /Pages 2 0 R >>")
    add(b"<< /Type /Pages /Kids [] /Count 0 >>")
    add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    kids: list[int] = []
    for lines in pages:
        if flipped_y:
            # Mimic Chromium/Quartz: a flipped page matrix so raw text-matrix y
            # grows downward. Correct reading order requires multiplying tm by cm.
            stream_lines = ["q", "1 0 0 -1 0 792 cm", "BT", f"/F1 {font_size} Tf"]
            for index, line in enumerate(lines):
                stream_lines.append(f"1 0 0 1 72 {32 + index * 14} Tm ({_escape(line)}) Tj")
            stream_lines.extend(["ET", "Q"])
        else:
            stream_lines = ["BT", f"/F1 {font_size} Tf", f"{line_spacing} TL",
                            f"{start_x} {start_y} Td"]
            for line in lines:
                stream_lines.append(f"({_escape(line)}) Tj T*")
            stream_lines.append("ET")
        for text, x, y in hidden_lines or []:
            # Text drawn at raw coordinates, typically outside the CropBox.
            stream_lines.extend(
                ["BT", f"/F1 {font_size} Tf", f"1 0 0 1 {x} {y} Tm ({_escape(text)}) Tj", "ET"]
            )
        stream = "\n".join(stream_lines).encode("latin-1", errors="replace")
        content_id = add(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
        page_dict = (
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox {_box(media_box)} "
        )
        if crop_box is not None:
            page_dict += f"/CropBox {_box(crop_box)} "
        if rotation:
            page_dict += f"/Rotate {rotation} "
        page_dict += (
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>"
        )
        page_id = add(page_dict.encode())
        kids.append(page_id)

    kids_ref = " ".join(f"{kid} 0 R" for kid in kids).encode()
    objects[pages_id - 1] = (
        b"<< /Type /Pages /Kids [" + kids_ref + b"] /Count " + str(len(kids)).encode() + b" >>"
    )

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_start = len(output)
    output += f"xref\n0 {len(objects) + 1}\n".encode()
    output += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        output += f"{offset:010d} 00000 n \n".encode()
    output += (
        b"trailer\n<< /Size "
        + str(len(objects) + 1).encode()
        + b" /Root 1 0 R >>\nstartxref\n"
        + str(xref_start).encode()
        + b"\n%%EOF\n"
    )
    return bytes(output)


TEXT_BOOK_PAGES = [
    [
        "Chapter 1 Introduction to Cell Biology",
        "The cell is the basic structural unit of all living organisms.",
        "Every cell is surrounded by a plasma membrane that controls exchange.",
        "In 1665 Robert Hooke observed cork cells under a microscope.",
    ],
    [
        "1.1 The Plasma Membrane",
        "The plasma membrane is a phospholipid bilayer with embedded proteins.",
        "It regulates the movement of ions and molecules into and out of the cell.",
        "Transport can be passive or active depending on energy use.",
    ],
    [
        "1.2 The Nucleus",
        "The nucleus contains the genetic material of the cell.",
        "It is bounded by a double membrane called the nuclear envelope.",
        "Ribosomes are assembled in the nucleolus inside the nucleus.",
    ],
    [
        "Chapter 2 Energy in the Cell",
        "Mitochondria produce ATP through oxidative phosphorylation.",
        "Chloroplasts convert light energy into chemical energy in plant cells.",
        "ATP is the main currency of energy in biological systems.",
    ],
]
