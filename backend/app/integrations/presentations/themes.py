from __future__ import annotations

from dataclasses import dataclass, field

LATIN_FONTS = ["Segoe UI", "Calibri", "Arial"]
ARABIC_FONTS = ["Noto Naskh Arabic", "Segoe UI", "Arial"]


@dataclass(frozen=True)
class Theme:
    key: str
    label_en: str
    label_ar: str
    background: str
    surface: str
    text: str
    muted: str
    accent: str
    accent_soft: str
    title_font_latin: str
    body_font_latin: str
    title_font_arabic: str
    body_font_arabic: str
    title_size: int
    body_size: int
    rule: str = ""
    extras: dict = field(default_factory=dict)


THEMES: dict[str, Theme] = {
    "academic_classic": Theme(
        key="academic_classic",
        label_en="Academic Classic",
        label_ar="أكاديمي كلاسيكي",
        background="FFFFFF",
        surface="F4F1EA",
        text="1F2933",
        muted="5B6770",
        accent="7B2D26",
        accent_soft="EADFD6",
        title_font_latin="Georgia",
        body_font_latin="Calibri",
        title_font_arabic="Traditional Arabic",
        body_font_arabic="Arial",
        title_size=34,
        body_size=19,
        rule="7B2D26",
    ),
    "modern_minimal": Theme(
        key="modern_minimal",
        label_en="Modern Minimal",
        label_ar="حديث بسيط",
        background="FFFFFF",
        surface="F6F7F9",
        text="111827",
        muted="6B7280",
        accent="1D4ED8",
        accent_soft="E8EEFC",
        title_font_latin="Segoe UI Semibold",
        body_font_latin="Segoe UI",
        title_font_arabic="Segoe UI",
        body_font_arabic="Segoe UI",
        title_size=32,
        body_size=19,
        rule="1D4ED8",
    ),
    "scientific_visual": Theme(
        key="scientific_visual",
        label_en="Scientific Visual",
        label_ar="علمي بصري",
        background="0F172A",
        surface="182236",
        text="F8FAFC",
        muted="B6C2D2",
        accent="38BDF8",
        accent_soft="1E3A5F",
        title_font_latin="Segoe UI Semibold",
        body_font_latin="Segoe UI",
        title_font_arabic="Segoe UI",
        body_font_arabic="Segoe UI",
        title_size=32,
        body_size=19,
        rule="38BDF8",
    ),
}

THEME_CHOICES = list(THEMES.keys())


def get_theme(key: str) -> Theme:
    return THEMES.get(key, THEMES["academic_classic"])


def theme_fonts(theme: Theme, language: str) -> tuple[str, str]:
    if language == "ar":
        return theme.title_font_arabic, theme.body_font_arabic
    return theme.title_font_latin, theme.body_font_latin
