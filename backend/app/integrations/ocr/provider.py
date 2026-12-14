"""OCR provider abstraction.

No engine is bundled. Tesseract is used only if actually installed on the machine; when it
is missing, the pipeline flags the page for human review and never fabricates text.
"""

from __future__ import annotations

import csv
import io
import shutil
import subprocess
from dataclasses import dataclass
from functools import lru_cache

from app.core.config import get_settings


@dataclass(slots=True)
class OcrWord:
    text: str
    left: int
    top: int
    width: int
    height: int
    confidence: float
    page_num: int = 1
    block_num: int = 0
    par_num: int = 0
    line_num: int = 0


@dataclass(slots=True)
class OcrResult:
    text: str
    confidence: float
    words: list[OcrWord]
    engine: str
    languages: str


class OcrProvider:
    name = "none"
    available = False

    def recognize(self, image_bytes: bytes) -> OcrResult:  # pragma: no cover - interface
        raise NotImplementedError


class NullOcrProvider(OcrProvider):
    name = "none"
    available = False

    def recognize(self, image_bytes: bytes) -> OcrResult:
        return OcrResult(text="", confidence=0.0, words=[], engine="none", languages="")


class TesseractOcrProvider(OcrProvider):
    name = "tesseract"
    available = True

    def __init__(self, command: str, languages: str, tessdata_dir: str = "") -> None:
        self.command = command
        self.languages = languages
        self.path = shutil.which(command) or command
        self.tessdata_dir = tessdata_dir

    def _tessdata_args(self) -> list[str]:
        return ["--tessdata-dir", self.tessdata_dir] if self.tessdata_dir else []

    def _has_language(self, lang: str) -> bool:
        try:
            result = subprocess.run(
                [self.path, *self._tessdata_args(), "--list-langs"],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            return lang in (result.stdout or "").split()
        except (OSError, subprocess.SubprocessError):
            return False

    def _effective_languages(self) -> str:
        requested = [lang for lang in self.languages.split("+") if lang]
        present = [lang for lang in requested if self._has_language(lang)]
        if not present:
            return "eng" if self._has_language("eng") else ""
        return "+".join(present)

    def recognize(self, image_bytes: bytes) -> OcrResult:
        languages = self._effective_languages()
        if not languages:
            return OcrResult(
                text="", confidence=0.0, words=[], engine="none", languages=""
            )
        try:
            result = subprocess.run(
                [
                    self.path,
                    *self._tessdata_args(),
                    "stdin",
                    "stdout",
                    "-l",
                    languages,
                    "--psm",
                    "3",
                    "tsv",
                ],
                input=image_bytes,
                capture_output=True,
                timeout=180,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return OcrResult(text="", confidence=0.0, words=[], engine="none", languages="")
        if result.returncode != 0 or not result.stdout:
            return OcrResult(text="", confidence=0.0, words=[], engine="none", languages=languages)
        text, confidence, words = _parse_tsv(result.stdout.decode("utf-8", errors="replace"))
        return OcrResult(
            text=text,
            confidence=confidence,
            words=words,
            engine="tesseract",
            languages=languages,
        )


def _parse_tsv(payload: str) -> tuple[str, float, list[OcrWord]]:
    reader = csv.DictReader(io.StringIO(payload), delimiter="\t", quoting=csv.QUOTE_NONE)
    words: list[OcrWord] = []
    confidences: list[float] = []
    lines: dict[tuple[str, str, str], list[str]] = {}
    for row in reader:
        text = (row.get("text") or "").strip()
        if not text:
            continue
        try:
            conf = float(row.get("conf") or -1)
        except ValueError:
            conf = -1
        if conf < 0:
            continue
        word = OcrWord(
            text=text,
            left=int(row.get("left") or 0),
            top=int(row.get("top") or 0),
            width=int(row.get("width") or 0),
            height=int(row.get("height") or 0),
            confidence=conf,
            page_num=int(row.get("page_num") or 1),
            block_num=int(row.get("block_num") or 0),
            par_num=int(row.get("par_num") or 0),
            line_num=int(row.get("line_num") or 0),
        )
        words.append(word)
        confidences.append(conf)
        key = (row.get("page_num") or "1", row.get("block_num") or "0", row.get("par_num") or "0")
        line_key = (key[0], key[1], row.get("line_num") or "0")
        lines.setdefault(line_key, []).append(text)
    text_out = "\n".join(" ".join(parts) for _, parts in sorted(lines.items()))
    avg = round(sum(confidences) / len(confidences), 2) if confidences else 0.0
    return text_out, avg, words


@lru_cache
def get_ocr_provider() -> OcrProvider:
    settings = get_settings()
    mode = (settings.ocr_provider or "auto").lower()
    if mode == "none":
        return NullOcrProvider()
    if mode in {"auto", "tesseract"}:
        command = shutil.which(settings.tesseract_cmd)
        if command:
            provider = TesseractOcrProvider(
                command, settings.tesseract_languages, settings.tesseract_tessdata
            )
            if provider._effective_languages():  # noqa: SLF001 - internal capability probe
                return provider
    return NullOcrProvider()


def ocr_available() -> bool:
    return get_ocr_provider().available
