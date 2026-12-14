"""Unicode normalization, visual-order repair, and extraction quality checks.

PDF producers disagree about text encoding in three independent ways:

1. Some store Arabic in presentation forms (U+FB50..U+FEFF) instead of base letters.
2. Some store Arabic already in *visual* (left-to-right glyph) order instead of
   logical order. Chromium-based producers emit logical order; macOS Quartz
   emits visual order.
3. Some text layers are simply corrupt (control/private-use characters,
   replacement characters, Farsi/Persian letter substitutions, or one glyph per
   chunk separated by spaces).

Normalization is deliberately split in two:

* ``normalize_extracted_text`` (evidence/navigation text) only repairs Arabic
  presentation forms. It never applies whole-string NFKC, because NFKC rewrites
  scientific notation (``H₂O`` -> ``H2O``, ``x²`` -> ``x2``, ``½`` -> ``1⁄2``,
  ``①`` -> ``1``). Original codepoints are preserved so quoted evidence keeps
  its meaning.
* ``search_normalize`` is the aggressive, lossy form. It applies NFKC, Arabic
  folding, diacritic removal, and case folding. It is stored separately in
  ``ContentBlock.search_text`` and is never displayed as evidence.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# Arabic letters: base blocks plus presentation-form blocks.
ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
ARABIC_BASE_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
ARABIC_PRESENTATION_RE = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]")
LATIN_RE = re.compile(r"[A-Za-z]")

# Script variants that a Quartz/PDF text layer emits when it mangles Arabic
# letters. They are legitimate in Persian/Urdu, so they are never rejected on
# their own; they only become evidence in combination with other signals.
FARSI_YEH = "\u06cc"
HEH_DOACHASHMEE = "\u06be"
PERSIAN_SPECIFIC = "\u06a9\u067e\u0686\u0698\u06af"  # ک پ چ ژ گ

ARABIC_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u08D3-\u08FF]")
TATWEEL_RE = re.compile(r"\u0640")

# Ligature glyphs are frequently emitted as their own chunk. Joining them with a
# space would create "scienti ﬁ c"; tabs/spaces must not be inserted around them.
LIGATURE_CHARS = frozenset("\ufb00\ufb01\ufb02\ufb03\ufb04\ufb05\ufb06")

# Punctuation must not be separated from the preceding word (RTL or LTR).
NO_SPACE_BEFORE = frozenset(".,:;!?،؛؟)]}»”’")
NO_SPACE_AFTER = frozenset("([{«“‘")

# Brackets are mirrored when reading a visual-order run back into logical order.
_BRACKET_MIRROR = str.maketrans("()[]{}", ")(][}{")

# Unicode categories that never belong in a healthy text layer. Cf (format
# characters such as ZWJ) is intentionally excluded because it can be legitimate.
_UNSAFE_CATEGORIES = frozenset({"Cc", "Co", "Cs", "Cn"})

_VISUAL_REVERSE_LTR_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.'’\-+/=]*")
_MULTISPACE_RE = re.compile(r" {2,}")
_REVERSED_BRACKET_RE = re.compile(r"\)\s*\(|\]\s*\[|\}\s*\{")
_SENTENCE_END_RE = re.compile(r"[.؟?!]")

_ARABIC_FOLDS = (
    ("أ", "ا"),
    ("إ", "ا"),
    ("آ", "ا"),
    ("ٱ", "ا"),
    ("ى", "ي"),
    ("ة", "ه"),
    ("ؤ", "و"),
    ("ئ", "ي"),
    # Persian/Urdu letter shapes that PDF text layers substitute for Arabic
    # letters. Folding them here makes standard-keyboard queries find the page
    # without changing the stored evidence codepoints.
    ("\u06cc", "ي"),
    ("\u06be", "ه"),
    ("\u06a9", "ك"),
    ("\u06af", "گ"),
)
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def _form_class(char: str) -> str | None:
    """Return the Arabic joining form ('I', 'M', 'F') encoded by a glyph."""
    try:
        name = unicodedata.name(char)
    except ValueError:
        return None
    if "ARABIC" not in name:
        return None
    if name.endswith("INITIAL FORM"):
        return "I"
    if name.endswith("MEDIAL FORM"):
        return "M"
    if name.endswith("FINAL FORM"):
        return "F"
    return None


def _word_orientation(word: str) -> bool | None:
    """True when the word's glyph forms prove visual order, False for logical."""
    forms = [form for form in (_form_class(char) for char in word) if form]
    if len(forms) < 2:
        return None
    # Logical order: initial/medial forms first, final/isolated form last.
    if forms[0] == "F" and forms[-1] in ("I", "M"):
        return True
    if forms[0] in ("I", "M") and forms[-1] == "F":
        return False
    return None


def visual_order_score(text: str) -> tuple[int, int]:
    """Count words whose glyph forms prove visual vs logical order."""
    visual = logical = 0
    for token in text.split():
        orientation = _word_orientation(token)
        if orientation is True:
            visual += 1
        elif orientation is False:
            logical += 1
    return visual, logical


def _reverse_embedded_ltr(text: str) -> str:
    """Reverse Latin/number runs back after the whole run was reversed."""
    return _VISUAL_REVERSE_LTR_RE.sub(lambda match: match.group(0)[::-1], text)


def repair_visual_order(text: str) -> str:
    """Convert a visual-order Arabic run to logical order."""
    reversed_text = text[::-1]
    reversed_text = _reverse_embedded_ltr(reversed_text)
    return reversed_text.translate(_BRACKET_MIRROR)


def normalize_arabic_presentation(text: str) -> str:
    """Map Arabic presentation forms (and Latin ligature glyphs) to base text.

    This is the safe subset of NFKC. Arabic presentation forms and typographic
    Latin ligatures are expanded, while math/enumerated characters are left
    exactly as the producer emitted them so ``H₂O``, ``x²``, ``½`` and ``①``
    survive in navigable and evidence text.
    """
    if not ARABIC_PRESENTATION_RE.search(text) and not any(
        char in LIGATURE_CHARS for char in text
    ):
        return text
    return "".join(
        unicodedata.normalize("NFKC", char)
        if ARABIC_PRESENTATION_RE.fullmatch(char) or char in LIGATURE_CHARS
        else char
        for char in text
    )


def normalize_extracted_text(text: str, *, visual: bool | None = None) -> str:
    """Normalize presentation forms and repair provable visual-order Arabic.

    The decision to reverse is based on Unicode joining-form evidence, so a
    logical-order run (for example Chromium output) is never reversed.

    ``visual`` lets the caller pass a page-level decision: individual chunks
    often carry too little joining-form evidence (for example a one-word chunk
    stored as ``لودج``), while the page as a whole proves visual order. When a
    page is known to be visual, chunks that contain no logical-order evidence
    are reversed even if they have none of their own.
    """
    if not text:
        return ""
    result = text
    if ARABIC_RE.search(result):
        chunk_visual, chunk_logical = visual_order_score(result)
        if visual is None:
            if chunk_visual > chunk_logical:
                result = repair_visual_order(result)
        elif visual and chunk_logical == 0:
            result = repair_visual_order(result)
    return normalize_arabic_presentation(result)


def evidence_normalize(text: str) -> str:
    """Normalize text for evidence and navigation while preserving notation.

    Unlike :func:`search_normalize` this keeps every non-Arabic codepoint, so
    subscripts, superscripts, fractions, circled numbers, and mathematical
    operators remain intact in stored evidence and quoted passages.
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    return normalize_arabic_presentation(text)


def search_normalize(text: str) -> str:
    """Aggressive, lossy normalization used only for the search index.

    This intentionally destroys notation (``H₂O`` -> ``h2o``) so a user typing
    plain ASCII can find the passage. The result is stored in a separate
    ``search_text`` column and is never shown as evidence.
    """
    text = unicodedata.normalize("NFKC", text or "")
    text = TATWEEL_RE.sub("", text)
    text = ARABIC_DIACRITICS_RE.sub("", text)
    text = text.translate(_ARABIC_DIGITS).translate(_PERSIAN_DIGITS)
    for source, target in _ARABIC_FOLDS:
        text = text.replace(source, target)
    text = text.lower()
    return re.sub(r"\s+", " ", text).strip()


def clean_line(text: str) -> str:
    """Trim a line while keeping deliberate multi-space column separators."""
    text = text.replace("\t", " ").strip()
    # Column gaps survive as runs of spaces; collapse longer runs to a stable width.
    return _MULTISPACE_RE.sub("   ", text)


def count_column_merge_lines(text: str) -> int:
    """Count lines that look like two columns merged into one line.

    A deliberate column separator is a run of spaces; when such a line also
    carries several sentence-ending marks, two independent text columns were
    interleaved. This is a layout signal, not proof of corruption.
    """
    count = 0
    for line in (text or "").splitlines():
        if "   " in line and len(_SENTENCE_END_RE.findall(line)) >= 2 and ARABIC_RE.search(line):
            count += 1
    return count


@dataclass(slots=True)
class ExtractionQuality:
    """Evidence-backed assessment of a page's extracted text layer."""

    char_count: int
    control_chars: int
    private_use_chars: int
    replacement_chars: int
    presentation_ratio: float
    single_char_token_ratio: float
    suspicious_ratio: float
    is_corrupt: bool
    reasons: list[str] = field(default_factory=list)
    confidence_penalty: float = 0.0
    arabic_token_count: int = 0
    short_token_ratio: float = 0.0
    farsi_yeh_count: int = 0
    heh_doachashmee_count: int = 0
    persian_specific_count: int = 0
    script_variant_ratio: float = 0.0
    column_merge_lines: int = 0
    reversed_bracket_pairs: int = 0
    unbalanced_bracket_lines: int = 0


def extraction_quality(text: str, *, column_merge_lines: int | None = None) -> ExtractionQuality:
    """Measure character damage, Arabic fragmentation, and script substitutions.

    Every reason is explainable from the text itself. Script variants are
    recorded but are *not* sufficient on their own to mark a page corrupt,
    because U+06CC and U+06BE are legitimate Persian/Urdu letters.
    """
    non_space = [char for char in text if not char.isspace()]
    count = len(non_space)
    if count == 0:
        return ExtractionQuality(
            char_count=0,
            control_chars=0,
            private_use_chars=0,
            replacement_chars=0,
            presentation_ratio=0.0,
            single_char_token_ratio=0.0,
            suspicious_ratio=0.0,
            is_corrupt=False,
            reasons=["No machine-readable text."],
            confidence_penalty=0.0,
        )

    control = sum(1 for char in non_space if unicodedata.category(char) in _UNSAFE_CATEGORIES)
    private_use = sum(1 for char in non_space if unicodedata.category(char) == "Co")
    replacement = text.count("\ufffd")
    arabic_ish = len(ARABIC_RE.findall(text))
    presentation = len(ARABIC_PRESENTATION_RE.findall(text))
    presentation_ratio = presentation / arabic_ish if arabic_ish else 0.0

    arabic_tokens = [token for token in text.split() if ARABIC_RE.search(token)]
    token_count = len(arabic_tokens)
    single_char = sum(
        1
        for token in arabic_tokens
        if len(token) == 1 and ARABIC_RE.fullmatch(token) is not None
    )
    single_char_ratio = single_char / token_count if token_count else 0.0
    short_tokens = sum(1 for token in arabic_tokens if len(ARABIC_RE.findall(token)) <= 3)
    short_token_ratio = short_tokens / token_count if token_count else 0.0

    farsi_yeh = text.count(FARSI_YEH)
    heh_doachashmee = text.count(HEH_DOACHASHMEE)
    persian_specific = sum(text.count(char) for char in PERSIAN_SPECIFIC)
    arabic_letters = len(ARABIC_BASE_RE.findall(text)) or 1
    script_variant_ratio = (farsi_yeh + heh_doachashmee) / arabic_letters

    reversed_pairs = len(_REVERSED_BRACKET_RE.findall(text))
    unbalanced = 0
    for line in text.splitlines():
        if ("(" in line or ")" in line) and line.count("(") != line.count(")"):
            unbalanced += 1

    suspicious = control + replacement
    suspicious_ratio = suspicious / count if count else 0.0
    merge_lines = (
        count_column_merge_lines(text) if column_merge_lines is None else column_merge_lines
    )

    reasons: list[str] = []
    if replacement:
        reasons.append(f"{replacement} replacement character(s) indicate undecodable glyphs")
    if control:
        reasons.append(
            f"{control} control/private-use character(s) "
            f"({suspicious_ratio:.1%} of the page text)"
        )
    if presentation_ratio > 0.15:
        reasons.append(
            f"{presentation_ratio:.0%} of Arabic characters are still presentation forms"
        )
    if single_char_ratio > 0.25:
        reasons.append(
            "Arabic letters are separated by spaces "
            f"({single_char_ratio:.0%} of Arabic tokens are single letters)"
        )
    if token_count >= 25 and short_token_ratio > 0.45:
        reasons.append(
            f"Unusual short-token distribution ({short_token_ratio:.0%} of Arabic tokens "
            "are three letters or fewer)"
        )
    if reversed_pairs >= 2:
        reasons.append(
            f"{reversed_pairs} reversed bracket pair(s) suggest interleaved or mirrored text"
        )

    penalty = min(
        0.9,
        suspicious_ratio * 8.0
        + (replacement / count if count else 0.0) * 20.0
        + presentation_ratio * 0.6
        + max(0.0, single_char_ratio - 0.15) * 1.2
        + (0.15 if token_count >= 25 and short_token_ratio > 0.45 else 0.0),
    )
    return ExtractionQuality(
        char_count=count,
        control_chars=control,
        private_use_chars=private_use,
        replacement_chars=replacement,
        presentation_ratio=round(presentation_ratio, 4),
        single_char_token_ratio=round(single_char_ratio, 4),
        suspicious_ratio=round(suspicious_ratio, 4),
        is_corrupt=bool(reasons),
        reasons=reasons,
        confidence_penalty=round(penalty, 4),
        arabic_token_count=token_count,
        short_token_ratio=round(short_token_ratio, 4),
        farsi_yeh_count=farsi_yeh,
        heh_doachashmee_count=heh_doachashmee,
        persian_specific_count=persian_specific,
        script_variant_ratio=round(script_variant_ratio, 4),
        column_merge_lines=merge_lines,
        reversed_bracket_pairs=reversed_pairs,
        unbalanced_bracket_lines=unbalanced,
    )


@dataclass(slots=True)
class OcrCandidate:
    """Separate OCR/manual-review routing decision.

    This is intentionally independent of the raw character count. A page with
    plenty of machine-readable text can still be a candidate when the text is
    fragmented, uses substituted Arabic letters, or was assembled from merged
    columns.
    """

    candidate: bool
    reasons: list[str] = field(default_factory=list)
    signals: dict[str, float] = field(default_factory=dict)

    @property
    def reason_text(self) -> str:
        return "; ".join(self.reasons)


def ocr_candidate_decision(
    text: str,
    *,
    quality: ExtractionQuality | None = None,
    needs_review: bool = False,
    column_merge_lines: int | None = None,
) -> OcrCandidate:
    """Decide whether a page needs OCR or manual review.

    Rules are cumulative and explainable. ``needs_review`` from the extraction
    pass routes the page unconditionally; quality/layout signals can route a
    page that is not otherwise flagged. Script variants (U+06CC / U+06BE) are
    only used in context: Arabic text, no Persian-specific letters, and a
    measurable substitution ratio.
    """
    text = text or ""
    quality = quality or extraction_quality(text, column_merge_lines=column_merge_lines)
    merge_lines = quality.column_merge_lines if column_merge_lines is None else column_merge_lines

    reasons: list[str] = []
    if not text.strip():
        reasons.append("No machine-readable text was extracted")
    if needs_review:
        reasons.append("Page is already flagged for human review")
    if quality.is_corrupt:
        reasons.extend(quality.reasons)

    script_variants = quality.farsi_yeh_count + quality.heh_doachashmee_count
    if (
        quality.arabic_token_count > 0
        and script_variants > 0
        and quality.persian_specific_count == 0
        and (
            quality.farsi_yeh_count >= 5
            or quality.heh_doachashmee_count >= 1
        )
        and quality.script_variant_ratio >= 0.01
    ):
        reasons.append(
            "Arabic script variants suggest substituted letters "
            f"(U+06CC x{quality.farsi_yeh_count}, U+06BE x{quality.heh_doachashmee_count})"
        )

    if quality.arabic_token_count >= 25 and quality.short_token_ratio > 0.35:
        reasons.append(
            f"Unusual short-token distribution ({quality.short_token_ratio:.0%} of "
            "Arabic tokens are three letters or fewer)"
        )
    if quality.single_char_token_ratio > 0.25:
        reasons.append(
            f"Excessive one-character Arabic chunks "
            f"({quality.single_char_token_ratio:.0%} of Arabic tokens)"
        )
    if merge_lines > 0:
        reasons.append(
            f"Mixed-column layout detected on {merge_lines} line(s); reading order may be broken"
        )
    if quality.reversed_bracket_pairs >= 1 and quality.arabic_token_count > 0:
        reasons.append(
            f"Corrupted bracket/punctuation order ({quality.reversed_bracket_pairs} reversed pair(s))"
        )
    if quality.unbalanced_bracket_lines >= 3 and quality.arabic_token_count > 0:
        reasons.append(
            f"Many lines have unbalanced brackets ({quality.unbalanced_bracket_lines})"
        )

    # De-duplicate while preserving order so the reason string stays readable.
    unique: list[str] = []
    for reason in reasons:
        if reason not in unique:
            unique.append(reason)

    return OcrCandidate(
        candidate=bool(unique),
        reasons=unique,
        signals={
            "arabic_tokens": quality.arabic_token_count,
            "short_token_ratio": quality.short_token_ratio,
            "single_char_token_ratio": quality.single_char_token_ratio,
            "farsi_yeh": quality.farsi_yeh_count,
            "heh_doachashmee": quality.heh_doachashmee_count,
            "script_variant_ratio": quality.script_variant_ratio,
            "column_merge_lines": merge_lines,
        },
    )
