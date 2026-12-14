from __future__ import annotations

from app.integrations.documents.pdf import detect_language
from app.integrations.documents.segmentation import detect_structure, segment_page_text
from app.services import verification as verify


def test_language_detection():
    assert detect_language("The cell is the basic unit of life.") == "en"
    assert detect_language("الخلية هي الوحدة الأساسية للحياة.") == "ar"
    assert detect_language("The cell الخلية is the unit وحدة of life.") == "mixed"
    assert detect_language("12345 ...") == "unknown"


def test_segmentation_detects_heading_and_paragraph():
    text = (
        "Chapter 1 Introduction to Cell Biology\n"
        "The cell is the basic structural unit of all living organisms. "
        "Every cell is surrounded by a plasma membrane.\n"
        "1.1 The Plasma Membrane\n"
        "The membrane is a phospholipid bilayer with embedded proteins.\n"
    )
    blocks = segment_page_text(text, page_number=3)
    types = [b.block_type for b in blocks]
    assert "heading" in types
    assert "paragraph" in types
    headings = [b.text for b in blocks if b.block_type == "heading"]
    assert any("Chapter 1" in h for h in headings)
    paragraphs = [b for b in blocks if b.block_type == "paragraph"]
    assert all(b.confidence > 0.5 for b in paragraphs)
    assert [b.order_index for b in blocks] == list(range(len(blocks)))


def test_segmentation_marks_low_confidence_for_ocr():
    blocks = segment_page_text(
        "Some scanned text that came from OCR.", page_number=1, extraction_method="ocr", base_confidence=0.4
    )
    assert blocks
    assert blocks[0].confidence < 0.6
    assert blocks[0].needs_review is True


def test_structure_detection_builds_chapters_and_lessons():
    pages = [
        (1, "Chapter 1 Introduction\nBody text."),
        (2, "1.1 First Topic\nBody text."),
        (3, "1.2 Second Topic\nBody text."),
        (4, "Chapter 2 Advanced\nBody text."),
    ]
    chapters = detect_structure(pages)
    assert len(chapters) == 2
    assert chapters[0]["start_page"] == 1
    assert chapters[0]["end_page"] == 3
    assert len(chapters[0]["lessons"]) == 2
    assert chapters[1]["start_page"] == 4


def test_structure_detection_without_headings_is_honest():
    chapters = detect_structure([(1, "just text"), (2, "more text")])
    assert len(chapters) == 1
    assert chapters[0]["end_page"] == 2


def test_verification_verified_claim():
    result = verify.verify_claim(
        "The cell is the basic structural unit of all living organisms.",
        "source_extract",
        [
            verify.EvidenceInput(
                block_text="The cell is the basic structural unit of all living organisms.",
                page_number=1,
                page_openable=True,
            )
        ],
    )
    assert result.status == "verified"
    assert result.confidence > 0.9


def test_verification_flags_changed_number_as_conflicting():
    result = verify.verify_claim(
        "In 1985 Robert Hooke observed cork cells under a microscope.",
        "manual_edit",
        [
            verify.EvidenceInput(
                block_text="In 1665 Robert Hooke observed cork cells under a microscope.",
                page_number=1,
                page_openable=True,
            )
        ],
    )
    assert result.status == "conflicting"
    assert "1985" in result.explanation
    assert result.blocking is True


def test_verification_marks_unrelated_claim_unsupported():
    result = verify.verify_claim(
        "Quantum entanglement enables faster-than-light communication.",
        "external",
        [
            verify.EvidenceInput(
                block_text="The nucleus contains the genetic material of the cell.",
                page_number=3,
                page_openable=True,
            )
        ],
    )
    assert result.status in {"unsupported", "partially_supported"}
    assert result.blocking is True


def test_verification_requires_openable_page():
    result = verify.verify_claim(
        "The nucleus contains the genetic material.",
        "source_extract",
        [verify.EvidenceInput(block_text="The nucleus contains the genetic material.", page_number=3, page_openable=False)],
    )
    assert result.status == "needs_human_review"


def test_verification_arabic_normalization():
    result = verify.verify_claim(
        "الخلية هي الوحدة الأساسية للحياة",
        "source_extract",
        [
            verify.EvidenceInput(
                block_text="الخليّة هي الوحدة الأساسيّة للحياة.",
                page_number=2,
                page_openable=True,
            )
        ],
    )
    assert result.status in {"verified", "partially_supported"}


def test_summary_blocks_export_on_critical_failures():
    summary = verify.summarise(['verified', 'conflicting', 'verified'])
    assert summary['verified'] == 2
    assert summary['blocking'] == 1
    assert summary['export_allowed'] is False
