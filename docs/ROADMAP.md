# Roadmap and Task Checklist

Legend: [x] done and tested · [~] in progress · [ ] not started

## Phase 0 — Environment & Architecture
- [x] Inspect directory, Node, Python, hardware, free disk
- [x] Decide project-local Python 3.13 (uv), no global changes
- [x] License audit and dependency register
- [x] PRD, Architecture, Decisions, Roadmap, AGENTS, README

## Phase 1 — Foundation
- [x] Backend skeleton: settings, DB engine, base model, migrations
- [x] Auth: register / login / logout / me, scrypt hashing, DB sessions, rate limit
- [x] Optional Google OAuth (config-gated, no extra scopes)
- [x] Workspaces + profiles + admin role
- [x] Storage abstraction with path guard
- [x] Audit log
- [x] Health endpoint + config endpoint
- [x] Frontend shell: router, layout, theme, locale (ar/en, RTL/LTR)
- [x] Auth screens, dashboard
- [x] Backend tests for auth + isolation
- [x] Frontend tests for locale/theme utilities

## Phase 2 — Book Library
- [x] Upload PDF (magic byte + size + parse validation), checksum, original preserved
- [x] Upload page photographs (multi-image, EXIF-safe)
- [x] Book metadata CRUD, search, archive, soft delete
- [x] Cover generation from first page
- [x] Library UI with processing status
- [x] Reader: authenticated page images, zoom, page nav, outline, text search
- [x] Tests with a generated real PDF

## Phase 3 — Processing
- [x] Job queue + worker loop + retries + error codes
- [x] Page rendering, text extraction, OCR detection
- [x] Block segmentation (heading / paragraph / table / figure)
- [x] Chapter + lesson detection
- [x] Confidence + needs_review flags
- [x] Manual correction endpoint + UI for flagged pages
- [x] Tests: English text PDF, Arabic text PDF, simulated scanned page

## Phase 4 — Presentation Engine
- [x] Lesson selection + config
- [x] Structured deck JSON (validated)
- [x] Three themes, RTL + LTR
- [x] PPTX export with title/content/references slide, professor/university info
- [x] Export opens in PowerPoint (validated zip/XML + round-trip read)
- [x] Tests: deck structure, PPTX validity, RTL attributes present

## Phase 5 — Verification
- [x] Claim extraction and evidence linking
- [x] Rule engine: coverage, numbers, entities, page openability
- [x] Statuses + explanations + method + timestamp
- [x] Export blockers + per-claim human resolution
- [x] Tests: tampered claim flips to conflicting / unsupported

## Phase 6 — Hybrid Editor
- [x] Visual editing (text, add/remove element, reorder, resize, theme)
- [x] AI chat editing with preview/apply, provider-gated
- [x] Version history + restore
- [x] Re-verification after edits

## Phase 7 — Pilot readiness
- [x] End-to-end run-through, security pass, RTL pass
- [x] Setup docs, `.env.example`, progress log

## Known limitations (honest list)
- OCR requires a locally installed Tesseract (or RapidOCR, needs approval); without it
  scanned pages are stored, rendered and flagged for review, never guessed.
- Table extraction is heuristic (column gap detection on text lines), not a layout model.
- AI features are off unless the owner configures a local/self-hosted provider.
- Figures are cropped from rendered pages when a page region is detected; no vector
  figure extraction.
