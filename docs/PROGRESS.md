# Build and Validation Log

This is a factual log of what was implemented and how it was verified. It distinguishes
tests that were actually run from features that remain unexercised.

## Environment

- Date of final validation: 2026-11-09
- OS: Windows (PowerShell)
- Python: 3.13.15 in `backend/.venv` (created with `uv`; global Python untouched)
- Node: npm project in `frontend/`
- Database: SQLite; default file `backend/app.db`
- Storage: local `storage/` with private `originals`, `page_images`, `assets`, `exports`

## Phase 0 — Foundation and decisions

Delivered:

- `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/DEPENDENCIES.md`,
  `docs/DECISIONS.md`, `docs/ROADMAP.md`, `AGENTS.md`, `.env.example`.
- Backend project initialized with FastAPI/SQLAlchemy/Alembic/Pydantic; first migration
  applied.
- Chosen document stack: `pypdf` + `pypdfium2`. `PyMuPDF` (AGPL) rejected. Docling
  rejected as disproportionately heavy for local-first use.
- Job processing uses a database queue and a separate worker process. No Redis/Celery.
- Page images are rendered and served by the authenticated API rather than exposing the
  PDF to the browser.

## Phase 1–2 — Auth, workspaces, library

Implemented:

- Registration, login, logout, session status, profile updates, display-name and password
  changes.
- `hashlib.scrypt` password hashes; random session tokens stored hashed; HttpOnly,
  SameSite=Lax cookies; optional `Secure` flag.
- Workspace creation per user, profile records, admin role.
- Rate limiting for registration/login.
- Optional Google OAuth routes gated by configuration.
- PDF upload (magic-byte and size validation, checksum, original preserved), multi-photo
  upload, metadata editing, archive/unarchive, soft delete/restore, cover image.
- Authenticated page-image route, page text detail, in-book search, outline.

Frontend: auth screens, dashboard, library grid, upload flow with Arabic/English labels
and RTL/LTR support.

## Phase 3 — Processing pipeline

Implemented in `backend/app/services/processing.py` and the worker:

- Rendering pages to PNG, text extraction, block segmentation
  (heading/paragraph/list item/table/figure), chapter and lesson detection, language
  detection, confidence and `needs_review` flags.
- Retryable jobs with attempt limits and recorded error codes.
- Manual page text correction and review resolution; book status updates accordingly.
- When Tesseract is absent, scanned pages are flagged for review with an explicit reason.
  No OCR text is fabricated.

## Phase 4–6 — Presentation, verification, editor

Implemented:

- Deterministic extractive `deck_builder`; each bullet is a sentence from a real content
  block and every slide stores page sources.
- `claim_exempt` elements for titles, section labels, and professor objectives.
- Rule-based `verification.py` (`rule_check_v1`): normalized token coverage plus number
  matching; unopenable pages become `needs_human_review`; reports are append-only.
- Export blockers for `unsupported`, `conflicting`, `needs_human_review`; per-claim
  resolutions recorded with user, note, and timestamp.
- PPTX export with professor/university metadata, references, and RTL-aware text; source
  page PDF export via `pypdf`.
- Editor: slide text/element edits, add/delete/reorder slides, theme changes, notes,
  version snapshots and restore, re-verification after edits.
- AI chat editing with preview/apply. When no provider is configured, preview reports
  `available: false` instead of failing.
- Verification UI, editor UI, and scaled 16:9 slide preview.

## Phase 7 — Extraction remediation (Gate 5.1 P0/P1)

The Gate 5.1 extraction gate failed on segmentation crashes, PDF line order, Arabic Unicode
handling, and corrupt-text detection. All P0 issues were fixed in application code, and the
same isolated fixtures/database were re-run without any runtime shim.

Delivered:

- `docs/EXTRACTION_REMEDIATION_REPORT.md` and `docs/EXTRACTION_REMEDIATION_RESULTS.json`.
- Segmentation crash fix (`BULLET_RE.match`), producer-independent device-space coordinates
  (`tm × cm`), per-page visual-order Arabic repair with NFKC, and quality-based
  `needs_review`/confidence penalties.
- P1 filters for footers, running headers, table rows, numbered list sentences and corrupt
  glyph lines; consecutive table lines merge into one `table` block.
- `BookPage.raw_text_original` (Alembic `7c1f4a2d9b60`) and Arabic variant folding in
  `books.search_blocks`.
- 24 regression tests in `backend/app/tests/test_extraction_remediation.py`.

Verified results on the preserved Gate 5.1 fixtures:

| Fixture | Metric | Before | After |
|---|---|---|---|
| F1 English | WER | 0.7817 | 0.0051 |
| F2 Arabic | CER | 0.6815 | 0.0014 |
| F5 tables | WER / table recall | 0.8107 / 0.0 | 0.0 / 1.0 |
| F6 mixed | CER | 0.8484 | 0.0238 |
| All fixtures | reading order | 0.0 | 1.0 |
| All fixtures | Arabic normalized search | 0/2 | 2/2 |

The real Arabic book's text layer is corrupt at the source (control/private-use characters,
substituted letters, non-standard codepoints). Visual-order and line-order pipeline bugs were
fixed; 46 of 55 pages (83.6%) are now flagged `needs_review`. Full recovery needs OCR or
manual review, which was not started (Tesseract is not installed). The real English book maps
5/5 pages and has no review flags.

## Phase 8 — OCR readiness and evidence integrity (Gate 5.3)

Gate 5.3 prepared the application for OCR integration without installing or running any OCR
engine. Reports: [`GATE_5_3_OCR_READINESS_REPORT.md`](GATE_5_3_OCR_READINESS_REPORT.md) and
[`GATE_5_3_OCR_READINESS_RESULTS.json`](GATE_5_3_OCR_READINESS_RESULTS.json).

Delivered and verified:

- OCR routing no longer depends on character count. Every `needs_review` page becomes an
  OCR/manual-review candidate, and a separate quality/layout decision catches pages with
  plenty of text but substituted letters, fragmented tokens, or merged columns.
- Real Arabic book: **55/55 pages are candidates**, including all 46 previously flagged pages
  and the nine previously missed pages `2, 3, 4, 5, 7, 11, 12, 13, 15`. These page numbers are
  regression cases only; no page number is hardcoded in application logic.
- Real English book: 0/5 candidates. Healthy synthetic Arabic (F2): 0/12. Mixed AR/EN (F6):
  0/10. Tables/figures (F5): 0/8.
- `is_corrupt` precision/recall on the audit ground truth: 48/55 corrupt pages detected, zero
  false positives among 47 healthy pages.
- Evidence normalization now preserves `H₂O`, `x²`, `½`, `①` and other notation. Aggressive
  normalization is confined to a new `content_blocks.search_text` column, and search still
  finds `H2O` for `H₂O`. Real-book queries work (`الحساسية` → 36 hits).
- OCR output is stored in `book_pages.ocr_text`, never replacing `raw_text`. `raw_text_original`
  is preserved. Unreviewed OCR/corrupt pages are ineligible evidence: a claim linked only to
  such a page becomes `needs_human_review` and export stays blocked. After a human correction
  the same page becomes eligible.
- Human corrections record `corrected_by`, `corrected_at`, and `AuditLog` entries.
- New migration `9a4f2c7d8e10` adds OCR state, correction metadata, and `search_text`.
- No OCR engine was installed or executed. All 55 candidates report `ocr_state=unavailable`.

## Automated test results (final run)

### Backend

```text
cd backend
.venv\Scripts\python.exe -m pytest -q
69 passed
```

```text
.venv\Scripts\python.exe -m ruff check
All checks passed
```

Coverage includes auth and workspace isolation, upload → processing → reader, metadata,
archive/soft delete/restore, segmentation, language detection, verification, deck
generation, PPTX export, tamper → 409 → resolve → export, editor operations, versions,
AI-unavailable behavior, and the Gate 5.1 extraction regressions (PDF coordinate
orientation, RTL/LTR assembly, Arabic normalization, corrupt-text detection, P1 structure and
table heuristics), plus Gate 5.3 OCR routing, Arabic script-variant/short-token detection,
notation preservation, search normalization, and evidence eligibility.

### Frontend

```text
cd frontend
npm run typecheck   # clean
npm run test        # 9 passed
npm run build       # succeeded (dist/index.html, CSS, JS)
npm run lint        # no errors; effect-sync warnings only
```

Unit tests cover locale key/placeholder parity, formatting helpers, and UI components.

## End-to-end validation

An isolated environment was used so the developer database and storage were not modified:

- Database: `C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\aaiw-e2e\e2e.db`
- Storage: `...\aaiw-e2e\storage`
- `AI_PROVIDER=none`, `OCR_PROVIDER=none`
- Backend on `127.0.0.1:8000`, worker in a separate process, Vite on `127.0.0.1:5173`
- Requests sent through `http://127.0.0.1:5173/api/v1` to exercise the real proxy and
  cookie flow.

The script generated a real 4-page PDF using the repository's test PDF factory. Results:

```
32 checks passed
```

Checks, in order:

1. Auth status reachable through the Vite proxy; starts unauthenticated.
2. Professor registration; session cookie issued; `/auth/me` works.
3. PDF upload; 4 pages detected.
4. Processing reaches `ready`; no pages need review for a text PDF.
5. Page text extracted; authenticated page image returns PNG bytes.
6. In-book search returns hits; outline recovers lessons.
7. Deck generated in deterministic mode with slides and sourced bullets.
8. Extractive claims verify against stored pages.
9. PPTX export returns a ZIP (`PK`) with the presentation content type.
10. Source-page PDF export returns `%PDF`.
11. Editing slide text is accepted.
12. Adding an unsupported number flips a claim to `conflicting`.
13. Export returns 409 while unresolved.
14. Professor resolution is recorded; export returns 200 afterwards.
15. Version history has at least two snapshots; restore succeeds.
16. AI edit preview returns `available: false` with a message, not an error.
17. A second professor gets a different workspace; accessing the first book returns 404.

Backend/worker/Vite logs contained no unhandled errors during the run. All background
processes were stopped and ports 8000/5173 were confirmed closed afterwards.

## Final packaging notes

- `README.md` documents setup, verification workflow, optional integrations, and the
  verified limitations.
- `.env.example` ships optional settings commented out, so copying it does not override the
  built-in SQLite/storage defaults with empty values.
- `backend/requirements.txt` and `backend/requirements-dev.txt` pin the validated
  environment; `backend/pyproject.toml` declares compatible ranges.
- `.gitignore` excludes secrets, local databases, private storage, virtualenvs, and build
  output.

## Explicitly not validated here

- Live Google OAuth against Google's servers (routes are config-gated and implemented, but
  no credentials were used).
- Actual Tesseract OCR output (Tesseract is not installed in this environment).
- A live local AI provider (none configured; the unavailable path was tested).
- PowerPoint application rendering of the exported PPTX (file structure and round-trip
  parsing were tested; visual rendering in Microsoft PowerPoint was not).
- Very large books near the configured limits, and concurrent multi-worker operation.
- Production PostgreSQL/object-storage deployment.

## Reproducing the validation

```powershell
# Backend
cd backend
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check

# Frontend
cd ..\frontend
npm run typecheck
npm run test
npm run build
npm run lint
```

For an isolated manual run, set `DATABASE_URL` and `STORAGE_ROOT` to new paths, run
`alembic upgrade head`, and start the backend, worker, and frontend as described in
`README.md`.
