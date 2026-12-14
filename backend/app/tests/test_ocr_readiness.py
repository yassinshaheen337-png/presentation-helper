"""Gate 5.3 regressions: OCR routing, Arabic corruption signals, notation safety.

These tests are deliberately deterministic and use no OCR engine. They cover the
classifier and evidence rules that decide whether a page can ever become
verified evidence.
"""

from __future__ import annotations

import re

from app.integrations.documents.text_processing import (
    count_column_merge_lines,
    evidence_normalize,
    extraction_quality,
    ocr_candidate_decision,
    search_normalize,
)
from app.services import verification as verify

HEALTHY_ARABIC = (
    "تُعد الحساسية الضوئية مقياساً علمياً دقيقاً يربط بين التعرض والإضاءة والكثافة. "
    "يعتمد تحليل المنحنيات على قياس الاستجابة الضوئية للمواد الحساسة في الظروف المعيارية. "
    "وتوضح التجارب المخبرية العلاقة بين زمن التعرض ودرجة السواد الناتجة عن التفاعل الكيميائي. "
    "لذلك يحرص الباحثون على معايرة الأجهزة قبل كل سلسلة قياسات لضمان دقة النتائج."
)

HEALTHY_ENGLISH = (
    "Photographic sensitometry measures the response of a light-sensitive material "
    "to controlled exposure. The characteristic curve relates exposure to density "
    "and is used to compare developers, films, and printing papers under standard "
    "laboratory conditions."
)

HEALTHY_MIXED = (
    "يستخدم تحليل الحساسية الضوئية photographic sensitometry لقياس استجابة المادة. "
    "The characteristic curve relates exposure to density in a reproducible way. "
    "وتعتمد المعايرة calibration على ظروف مخبرية ثابتة قبل كل تجربة."
)


# --------------------------------------------------------------------------- notation
def test_evidence_normalization_preserves_scientific_notation():
    source = "H₂O and x² and ½ and ① and ∑ √ ∫ ≤ ≥ ± °C"
    assert evidence_normalize(source) == source


def test_evidence_normalization_still_repairs_arabic_presentation_forms():
    assert evidence_normalize("أﺳﺎﺳﻴﺎت") == "أساسيات"


def test_search_normalization_is_lossy_but_finds_ascii_forms():
    assert search_normalize("H₂O") == "h2o"
    assert search_normalize("x²") == "x2"
    assert search_normalize("١٢٣") == "123"
    assert search_normalize("أساسيات") == "اساسيات"
    # Diacritics and tatweel are removed for search only.
    assert search_normalize("مُحَاضَرة") == "محاضره"


def test_evidence_text_is_never_the_search_text():
    source = "H₂O"
    assert search_normalize(source) != source
    assert evidence_normalize(source) == source


# --------------------------------------------------------------------------- quality
def test_healthy_arabic_is_not_corrupt_and_not_an_ocr_candidate():
    quality = extraction_quality(HEALTHY_ARABIC)
    decision = ocr_candidate_decision(HEALTHY_ARABIC, quality=quality, needs_review=False)
    assert quality.is_corrupt is False
    assert decision.candidate is False, decision.reasons


def test_healthy_english_is_not_routed_to_ocr():
    quality = extraction_quality(HEALTHY_ENGLISH)
    decision = ocr_candidate_decision(HEALTHY_ENGLISH, quality=quality, needs_review=False)
    assert quality.is_corrupt is False
    assert decision.candidate is False, decision.reasons


def test_healthy_mixed_arabic_english_is_not_routed_to_ocr():
    quality = extraction_quality(HEALTHY_MIXED)
    decision = ocr_candidate_decision(HEALTHY_MIXED, quality=quality, needs_review=False)
    assert quality.is_corrupt is False
    assert decision.candidate is False, decision.reasons


def test_flagged_page_is_a_candidate_regardless_of_character_count():
    decision = ocr_candidate_decision(
        HEALTHY_ARABIC, needs_review=True, column_merge_lines=0
    )
    assert decision.candidate is True
    assert any("flagged" in reason for reason in decision.reasons)


def test_shattered_glyph_run_is_corrupt_and_routed():
    text = "ا ل ت ع ر ض إ ل ى ا ل ك ث ا ف ة"
    quality = extraction_quality(text)
    decision = ocr_candidate_decision(text, quality=quality)
    assert quality.is_corrupt is True
    assert quality.single_char_token_ratio > 0.25
    assert decision.candidate is True


def test_farsi_yeh_and_heh_doachashmee_are_contextual_not_automatic():
    # Arabic text corrupted into Persian letter shapes. It must be a candidate,
    # but the codepoints themselves are preserved and the rule is explainable.
    corrupt = "علم قیاس الحساسیة الضوئیة ھو العلم الذي یُعنى بقیاس الضوء والكثافة"
    quality = extraction_quality(corrupt)
    decision = ocr_candidate_decision(corrupt, quality=quality)
    assert quality.farsi_yeh_count >= 5
    assert quality.heh_doachashmee_count >= 1
    assert quality.persian_specific_count == 0
    assert decision.candidate is True
    assert any("script variants" in reason for reason in decision.reasons)
    assert "\u06cc" in corrupt and "\u06be" in corrupt


def test_legitimate_persian_text_is_not_rejected_for_script_variants():
    # Persian-specific letters (U+06A9 etc.) disable the substitution rule.
    persian = (
        "کتاب فارسی شامل واژههای گوناگون است و نویسندگان میکوشند "
        "معنای دقیق عبارت را در متن حفظ کنند بدون آنکه ساختار جمله آسیب ببیند"
    )
    quality = extraction_quality(persian)
    decision = ocr_candidate_decision(persian, quality=quality)
    assert quality.persian_specific_count > 0
    assert not any("script variants" in reason for reason in decision.reasons)


def test_column_merge_layout_signal_routes_to_ocr():
    text = (
        "المفھوم والنشأة والمصطلحات.   التعرض والكثافة ومنحنى الخاصیة.   "
        "أنظمة قیاس الحساسیة والقیاس الضوئي."
    )
    assert count_column_merge_lines(text) >= 1
    decision = ocr_candidate_decision(
        text, column_merge_lines=count_column_merge_lines(text)
    )
    assert decision.candidate is True
    assert any("Mixed-column" in reason for reason in decision.reasons)


def test_unbalanced_brackets_alone_do_not_flag_healthy_mixed_text():
    text = HEALTHY_MIXED + " (Figure 2"
    quality = extraction_quality(text)
    decision = ocr_candidate_decision(text, quality=quality)
    assert quality.reversed_bracket_pairs == 0
    assert decision.candidate is False, decision.reasons


def test_reversed_bracket_pairs_are_routed():
    text = HEALTHY_ARABIC + " ) ( ] ["
    quality = extraction_quality(text)
    decision = ocr_candidate_decision(text, quality=quality)
    assert quality.reversed_bracket_pairs >= 2
    assert decision.candidate is True


def test_short_healthy_text_is_not_corrupt_but_can_be_routed_by_review_flag():
    short = "الخلية وحدة البناء."
    quality = extraction_quality(short)
    assert quality.is_corrupt is False
    assert ocr_candidate_decision(short, quality=quality, needs_review=False).candidate is False
    assert ocr_candidate_decision(short, quality=quality, needs_review=True).candidate is True


def test_long_severely_corrupted_text_remains_a_candidate():
    text = ("ا ل خ ل ي ة و ح د ة ا ل ب ن ا ء " * 40)
    quality = extraction_quality(text)
    decision = ocr_candidate_decision(text, quality=quality)
    assert quality.char_count > 500
    assert decision.candidate is True


# --------------------------------------------------------------------------- evidence
def test_ineligible_corrupted_page_cannot_be_verified():
    claim = "The cell is the basic unit of life."
    evidence = [
        verify.EvidenceInput(
            block_text="The cell is the basic unit of life.",
            page_number=3,
            page_openable=True,
            eligible=False,
            ineligible_reason="Page 3 needs review",
        )
    ]
    result = verify.verify_claim(claim, "book", evidence)
    assert result.status == verify.STATUS_REVIEW
    assert result.blocking is True


def test_ocr_page_cannot_be_verified_as_evidence():
    evidence = [
        verify.EvidenceInput(
            block_text="The cell is the basic unit of life.",
            page_number=4,
            page_openable=True,
            eligible=False,
            ineligible_reason="Page 4 has OCR/unreviewed text",
        )
    ]
    result = verify.verify_claim("The cell is the basic unit of life.", "book", evidence)
    assert result.status == verify.STATUS_REVIEW


def test_eligible_page_still_verifies_after_ineligible_evidence_is_filtered():
    evidence = [
        verify.EvidenceInput(
            block_text="The cell is the basic unit of life.",
            page_number=3,
            page_openable=True,
            eligible=True,
        ),
        verify.EvidenceInput(
            block_text="garbled OCR output",
            page_number=4,
            page_openable=True,
            eligible=False,
            ineligible_reason="Page 4 has OCR/unreviewed text",
        ),
    ]
    result = verify.verify_claim("The cell is the basic unit of life.", "book", evidence)
    assert result.status == verify.STATUS_VERIFIED
    assert result.source_pages == [3]


def test_scientific_claim_checks_numbers_against_evidence_notation():
    evidence = [
        verify.EvidenceInput(
            block_text="Water is H₂O and the angle is 104.5 degrees.",
            page_number=7,
            page_openable=True,
            eligible=True,
        )
    ]
    result = verify.verify_claim("Water is H2O with 104.5 degrees.", "book", evidence)
    assert result.status in {verify.STATUS_VERIFIED, verify.STATUS_PARTIAL}
    # The numeric check must not trip over subscript formatting.
    assert "do not match" not in result.explanation


def test_no_corrupted_codepoint_is_destroyed_by_evidence_normalization():
    source = "H₂O x² ½ ① ١٢٣ ۱۲۳"
    assert evidence_normalize(source) == source
    assert re.search("H₂O", evidence_normalize(source)) is not None
