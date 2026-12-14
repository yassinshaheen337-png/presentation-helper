# Product Requirements Document — Academic AI Workspace

Status: v1.0 (Phase 0)
Owner: Product Owner (professor)
Engineering: OpenCode agent team

## 1. Problem

University professors hold their teaching material in books, lecture notes and scanned
photographs. Turning that material into lecture-ready presentations is slow, and the
result is normally unverifiable: nobody can tell whether a slide claim actually comes
from the book being taught.

## 2. Product principle

**Every academic claim should be traceable to its original source whenever it is
presented as verified.**

If a claim cannot be linked to an openable source page, the system must say so. It must
never invent content, citations, page numbers, figures or references.

## 3. Target users

- Primary: university professors and academic staff.
- Secondary: teaching assistants preparing material under a professor's workspace.
- Each user owns a private workspace. No cross-workspace visibility.

## 4. Languages

- Interface: Arabic (RTL) and English (LTR), equally polished, Arabic-first when Arabic
  is selected.
- Content: Arabic, English and mixed.

## 5. Scope of the MVP (must be real and tested)

| # | Capability | Acceptance criteria |
|---|------------|---------------------|
| 1 | Auth | Register, login, logout, session persistence, optional Google OAuth, admin role |
| 2 | Isolation | Every book/book page/block/presentation/asset scoped to a workspace; guessing an ID returns 404, not data |
| 3 | Library | Upload PDF and photographs, metadata CRUD, search, archive, delete, processing status, cover preview |
| 4 | Original preservation | Uploaded bytes stored unchanged under a generated UUID path, checksum recorded |
| 5 | Processing | Validate → store → job → page render → text extraction or OCR → heading/paragraph/table/figure blocks → chapter/lesson tree → confidence → needs_review |
| 6 | Reader | Page image, zoom, page navigation, chapter/lesson outline, text search, block→page jump, extraction warnings |
| 7 | Generation | Select lessons + settings → validated structured slide JSON → three themes → PPTX |
| 8 | Verification | Claim-level statuses with evidence, explanation, method, timestamp; export blocker on critical failure |
| 9 | Editor | Visual slide editing, reorder, element add/remove/resize, chat edits with preview, version history |
| 10 | Export | Editable PPTX (RTL + LTR), PDF of selected original pages |
| 11 | Zero-cost operation | Runs fully offline with no AI provider configured; AI features show a configuration notice |

## 6. Explicit non-goals (MVP)

- AI image generation.
- Animation/film-style timeline editor.
- Mobile native apps.
- Real-time collaboration.
- Model training or fine-tuning.
- Any paid API, paid font, paid template or paid hosting required to run.

## 7. Verification model

Statuses: `verified`, `partially_supported`, `unsupported`, `conflicting`,
`needs_human_review`.

Rules enforced in code:

1. A claim is only `verified` when a stored evidence block exists, belongs to the same
   book, and its page is readable.
2. Numbers, units and proper nouns in a claim must appear in the evidence; otherwise the
   status is downgraded.
3. Model confidence is never treated as evidence. Two models agreeing is not proof.
4. Text produced by an AI provider that is not present in the source is `external` and
   cannot be exported as verified.
5. Verification history is append-only; editing a slide re-runs verification and keeps
   the prior report.

## 8. Success criteria for the pilot

- A professor uploads an Arabic scanned-book photo set and an English text PDF.
- Both appear in the library with correct metadata and status.
- Reader opens the original page and shows extracted text next to it.
- Selecting two lessons produces a 10-slide deck that opens in PowerPoint.
- Deliberately editing a claim (e.g. changing "1965" to "1985") flips verification to
  `conflicting` and blocks export until resolved.
- Interface fully usable in Arabic RTL and English LTR, light and dark.
