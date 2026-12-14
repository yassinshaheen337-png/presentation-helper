"""Claim-level academic verification.

Design: rule-based, reproducible, and conservative. A claim is `verified` only when its
stored evidence exists, belongs to the same book, its page can be opened, and the claim
text is substantially contained in the evidence with matching numbers. Model confidence is
never used as evidence, and no status is ever derived from "the AI said so".
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime

from app.core.security import utcnow

ARABIC_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
TATWEEL = re.compile(r"\u0640")
NON_WORD = re.compile(r"[^\w\u0600-\u06FF]+", re.UNICODE)
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
LATIN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have",
    "has", "had", "not", "but", "you", "your", "our", "their", "its", "into", "than",
    "من", "في", "على", "إلى", "الى", "عن", "أن", "ان", "هذا", "هذه", "ذلك", "التي",
    "الذي", "كان", "كانت", "هو", "هي", "مع", "أو", "او", "ثم", "قد", "كل", "بعد",
    "قبل", "بين", "كما", "ولا", "و",
}

STATUS_VERIFIED = "verified"
STATUS_PARTIAL = "partially_supported"
STATUS_UNSUPPORTED = "unsupported"
STATUS_CONFLICTING = "conflicting"
STATUS_REVIEW = "needs_human_review"

BLOCKING_STATUSES = {STATUS_UNSUPPORTED, STATUS_CONFLICTING, STATUS_REVIEW}


def normalize(text: str) -> str:
    # NFKC is used here only for comparison. Stored evidence keeps its original
    # codepoints, but a claim written as "H2O" must match evidence "H₂O".
    text = unicodedata.normalize("NFKC", text or "")
    text = text.translate(ARABIC_DIGITS).translate(LATIN_DIGITS)
    text = ARABIC_DIACRITICS.sub("", text)
    text = TATWEEL.sub("", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    text = text.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    text = text.lower()
    text = NON_WORD.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text: str) -> set[str]:
    return {tok for tok in normalize(text).split() if len(tok) >= 3 and tok not in STOPWORDS}


def numbers(text: str) -> set[str]:
    return set(NUMBER_RE.findall(normalize(text)))


@dataclass(slots=True)
class VerificationResult:
    status: str
    confidence: float
    evidence_text: str
    source_pages: list[int]
    explanation: str
    method: str = "rule_check_v1"

    @property
    def blocking(self) -> bool:
        return self.status in BLOCKING_STATUSES


@dataclass(slots=True)
class EvidenceInput:
    block_text: str
    page_number: int
    page_openable: bool
    eligible: bool = True
    ineligible_reason: str = ""


def verify_claim(
    claim_text: str,
    claim_origin: str,
    evidence: list[EvidenceInput],
) -> VerificationResult:
    text = (claim_text or "").strip()
    if not text:
        return VerificationResult(
            status=STATUS_REVIEW,
            confidence=0.0,
            evidence_text="",
            source_pages=[],
            explanation="Empty claim text; nothing can be verified.",
        )

    if not evidence:
        if claim_origin == "external":
            return VerificationResult(
                status=STATUS_REVIEW,
                confidence=0.0,
                evidence_text="",
                source_pages=[],
                explanation=(
                    "External claim with no source-page evidence. Keep it only with an explicit "
                    "attribution and a human decision."
                ),
            )
        return VerificationResult(
            status=STATUS_UNSUPPORTED,
            confidence=0.0,
            evidence_text="",
            source_pages=[],
            explanation="No evidence block is linked to this claim.",
        )

    unopened = [e.page_number for e in evidence if not e.page_openable]
    if len(unopened) == len(evidence):
        return VerificationResult(
            status=STATUS_REVIEW,
            confidence=0.0,
            evidence_text=evidence[0].block_text[:1200],
            source_pages=[e.page_number for e in evidence],
            explanation=(
                "Linked evidence pages could not be opened, so the claim cannot be marked "
                "verified. Fix the page images or re-link the evidence."
            ),
        )

    # Corrupted or unreviewed OCR pages are never valid evidence. If every linked
    # page is ineligible, the claim needs a human decision rather than a false pass.
    eligible_evidence = [e for e in evidence if e.eligible]
    if not eligible_evidence:
        reasons = sorted({e.ineligible_reason for e in evidence if e.ineligible_reason})
        return VerificationResult(
            status=STATUS_REVIEW,
            confidence=0.0,
            evidence_text=evidence[0].block_text[:1200],
            source_pages=[e.page_number for e in evidence],
            explanation=(
                "All linked evidence pages are flagged for review, contain OCR text, or "
                "have no reliable text layer, so the claim cannot be verified."
                + (" Reasons: " + "; ".join(reasons) + "." if reasons else "")
            ),
        )
    evidence = eligible_evidence

    evidence_text = "\n".join(e.block_text for e in evidence)
    claim_tokens = tokens(text)
    evidence_tokens = tokens(evidence_text)
    if not claim_tokens:
        return VerificationResult(
            status=STATUS_REVIEW,
            confidence=0.0,
            evidence_text=evidence_text[:1200],
            source_pages=[e.page_number for e in evidence],
            explanation="Claim contains no comparable words.",
        )

    shared = claim_tokens & evidence_tokens
    coverage = len(shared) / len(claim_tokens)

    claim_numbers = numbers(text)
    evidence_numbers = numbers(evidence_text)
    missing_numbers = claim_numbers - evidence_numbers

    if missing_numbers:
        return VerificationResult(
            status=STATUS_CONFLICTING,
            confidence=round(coverage, 3),
            evidence_text=evidence_text[:1200],
            source_pages=[e.page_number for e in evidence],
            explanation=(
                "Numbers in the claim do not match the linked source page. Claim says "
                + ", ".join(sorted(missing_numbers))
                + (
                    "; the source says " + ", ".join(sorted(evidence_numbers)) + "."
                    if evidence_numbers
                    else "; the source page contains no such figure."
                )
                + " This factual mismatch blocks export."
            ),
        )

    if coverage >= 0.82:
        status = STATUS_VERIFIED
        explanation = (
            f"{round(coverage * 100)}% of the claim's significant words appear in the linked "
            "source text, and all numbers match."
        )
    elif coverage >= 0.55:
        status = STATUS_PARTIAL
        explanation = (
            f"{round(coverage * 100)}% of the claim's significant words appear in the linked "
            "source. Reworded or condensed claims are only partially supported."
        )
    else:
        status = STATUS_UNSUPPORTED
        explanation = (
            f"Only {round(coverage * 100)}% of the claim's significant words appear in the "
            "linked source. The claim may come from outside the book."
        )

    if claim_origin == "ai_rewrite" and status == STATUS_VERIFIED:
        explanation += " Text was produced by an AI rewrite of the source sentence."

    return VerificationResult(
        status=status,
        confidence=round(coverage, 3),
        evidence_text=evidence_text[:1200],
        source_pages=sorted({e.page_number for e in evidence}),
        explanation=explanation,
    )


def summarise(statuses: list[str]) -> dict:
    counts = {
        STATUS_VERIFIED: 0,
        STATUS_PARTIAL: 0,
        STATUS_UNSUPPORTED: 0,
        STATUS_CONFLICTING: 0,
        STATUS_REVIEW: 0,
    }
    for status in statuses:
        if status in counts:
            counts[status] += 1
    blocking = counts[STATUS_UNSUPPORTED] + counts[STATUS_CONFLICTING] + counts[STATUS_REVIEW]
    return {
        "total": len(statuses),
        "verified": counts[STATUS_VERIFIED],
        "partially_supported": counts[STATUS_PARTIAL],
        "unsupported": counts[STATUS_UNSUPPORTED],
        "conflicting": counts[STATUS_CONFLICTING],
        "needs_human_review": counts[STATUS_REVIEW],
        "blocking": blocking,
        "export_allowed": blocking == 0,
    }


def checked_at() -> datetime:
    return utcnow()
