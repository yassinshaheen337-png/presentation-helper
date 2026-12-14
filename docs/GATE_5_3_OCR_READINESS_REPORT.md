# Gate 5.3 — OCR Readiness & Evidence Integrity

**Status:** complete; pass with documented limitations. No OCR engine was installed or executed.
**Date:** 2026-11-18
**Pipeline version:** `pipeline-1.1`
**Machine-readable results:** [`GATE_5_3_OCR_READINESS_RESULTS.json`](GATE_5_3_OCR_READINESS_RESULTS.json)
**Inputs audited:** [`GATE_5_2_INDEPENDENT_AUDIT.md`](GATE_5_2_INDEPENDENT_AUDIT.md), [`GATE_5_2_INDEPENDENT_AUDIT.json`](GATE_5_2_INDEPENDENT_AUDIT.json), [`EXTRACTION_REMEDIATION_REPORT.md`](EXTRACTION_REMEDIATION_REPORT.md)

All validation ran against an isolated database and storage under
`C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\gate53\`. The application database and
`storage/` were not modified.

---

## 1. Verdict

| Requirement | Result |
|---|---|
| Every `needs_review` page routed to OCR/manual review | **Pass** — routing no longer depends on character count |
| All 46 previously flagged real Arabic pages are candidates | **Pass** — 46/46 |
| All 9 previously missed real Arabic pages are candidates | **Pass** — 9/9 (pages 2, 3, 4, 5, 7, 11, 12, 13, 15) |
| English book not falsely routed | **Pass** — 0/5 pages |
| Healthy synthetic Arabic/mixed books not falsely routed | **Pass** — 0/12 and 0/10 pages |
| U+06CC / U+06BE never auto-reject | **Pass** — contextual rule requires Arabic text, no Persian-specific letters, and a measured ratio |
| Scientific notation preserved in evidence/navigation | **Pass** — `H₂O`, `x²`, `½`, `①` unchanged |
| Search remains useful without changing evidence | **Pass** — separate `search_text` column and `search_normalize` |
| Corrupted/OCR page can never be verified evidence | **Pass** — ineligible pages force `needs_human_review` |
| Original text layer preserved | **Pass** — OCR stored separately; `raw_text_original` retained |
| Human correction audit trail | **Pass** — `corrected_by`, `corrected_at`, `AuditLog` entries |
| No OCR executed or fabricated | **Pass** — provider `none`; 55 pages reported `ocr_state=unavailable` |

**Not claimed:** OCR accuracy, OCR throughput, or language-pack behaviour. Those require a
real Tesseract installation and are explicitly deferred.

---

## 2. Root causes

| ID | Root cause | Consequence |
|---|---|---|
| RC-1 | OCR ran only when `len(raw_text.strip()) < 40`. | Long but corrupted Arabic pages were never routed. |
| RC-2 | Quality checks covered control characters, presentation forms, and single-letter runs only. | Nine genuinely corrupt pages passed as healthy: they contained substituted letters, short-token fragmentation, and merged columns. |
| RC-3 | Whole-string NFKC was applied to navigable text. | `H₂O → H2O`, `x² → x2`, `½ → 1⁄2`, `① → 1`; quoted evidence lost scientific meaning. |
| RC-4 | OCR output replaced `raw_text`, and text existence was enough to be evidence. | Unreviewed OCR could silently overwrite the source layer and support a `verified` claim. |
| RC-5 | Search folded a small set of Arabic letters on the evidence column and ignored Persian-shaped variants. | Standard-keyboard queries missed the real book, and search semantics were coupled to display text. |

---

## 3. What changed

### 3.1 Routing (P0)

`backend/app/integrations/documents/text_processing.py`

- New `ocr_candidate_decision(text, quality, needs_review, column_merge_lines)`.
- A page is a candidate when **any** of these holds:
  - it is already `needs_review` (unconditional, independent of character count);
  - the extracted text layer is empty;
  - `extraction_quality` marks it corrupt;
  - Arabic script variants are present in context (see 3.2);
  - short-token ratio exceeds 0.35 with at least 25 Arabic tokens;
  - single-character Arabic token ratio exceeds 0.25;
  - source layout shows merged columns;
  - reversed bracket pairs or many unbalanced bracket lines occur in Arabic text.
- Reasons are human-readable and stored in `book_pages.ocr_candidate_reason`.

`backend/app/services/processing.py`

- Removed the character-count trigger. Every page now receives a quality assessment and a
  separate OCR candidate decision.
- A candidate page is always `needs_review = True`; the decision is independent of how much
  text was extracted.
- No page numbers are hardcoded. Pages 2, 3, 4, 5, 7, 11, 12, 13, 15 are only regression cases.

### 3.2 Arabic corruption detection (P0)

`extraction_quality` now records and explains:

- control/private-use/replacement characters;
- Arabic presentation-form ratio;
- single-character Arabic token ratio;
- short-token (≤3 letters) ratio;
- U+06CC Farsi Yeh and U+06BE Heh Doachashmee counts;
- Persian-specific letter counts (`ک پ چ ژ گ`);
- column-merge lines;
- reversed bracket pairs and unbalanced bracket lines.

The script-variant rule is intentionally contextual:

```
arabic tokens > 0
AND (U+06CC >= 5 OR U+06BE >= 1)
AND persian-specific letters == 0
AND script-variant ratio >= 1% of Arabic letters
```

If Persian-specific letters are present, the rule does not fire. This avoids rejecting
legitimate Persian/Urdu documents while catching the Arabic book's substitutions.
Original codepoints are preserved in evidence; only `search_text` folds them.

### 3.3 Normalization (P1)

- `evidence_normalize` / `normalize_extracted_text`: maps **only** Arabic presentation forms
  and Latin ligature glyphs. Everything else is preserved byte-for-byte.
- `search_normalize`: applies NFKC, Arabic folding, diacritic/tatweel removal, digit folding,
  and case folding. It is stored in `content_blocks.search_text` and never displayed.
- Verification comparison applies NFKC internally so a claim written as `H2O` matches
  evidence `H₂O`, without changing the stored evidence string.

### 3.4 Evidence integrity (P0)

`backend/app/services/verification.py`

- `EvidenceInput` gained `eligible` and `ineligible_reason`.
- If every linked page is ineligible, the claim becomes `needs_human_review` (blocking export),
  with an explanation naming the pages.
- Ineligible pages are filtered out; eligible pages still verify normally.

`backend/app/services/presentation_service.py`

- `_page_evidence_state` marks a page ineligible when:
  - `needs_review` is true;
  - `ocr_candidate` is true;
  - `extraction_method` is `ocr` or `none`.
- The rendered page image remains openable for the reviewer.

`backend/app/models/library.py` + migration `9a4f2c7d8e10`

- `book_pages`: `ocr_candidate`, `ocr_candidate_reason`, `ocr_text`, `ocr_state`,
  `corrected_by`, `corrected_at`.
- `content_blocks`: `search_text`.
- Normalization is non-destructive: `raw_text` is the text layer, `raw_text_original` is the
  pre-normalization extraction, and OCR text lives only in `ocr_text`.

`backend/app/api/v1/books.py` + `book_service.py`

- `PageOut` exposes original text, OCR candidate state/reason, OCR text, OCR state, and
  correction metadata.
- Manual correction preserves the original text if it was not already stored, records
  `corrected_by`/`corrected_at`, and writes `AuditLog` entries for text correction and review
  resolution.
- Marking a page reviewed sets `ocr_state=reviewed` and clears `ocr_candidate`.

Frontend (`BookWorkspacePage.tsx`, `types/index.ts`, `locales/{en,ar}.ts`)

- Review panel shows the rendered page image, the editable text, the preserved original text,
  the OCR candidate reason, and OCR text marked **unverified — not evidence**.
- Missing OCR is surfaced explicitly: "No OCR engine is installed…".

### 3.5 Search

`backend/app/repositories/books.py`

- Search uses `coalesce(search_text, text)` and `search_normalize(query)`.
- Real-book queries now work: `الحساسية` → 36 hits, `الضوئية` → 26, `قياس` → 35.
- Snippets are taken from `block.text`, so displayed evidence is never normalized.

---

## 4. Quality-classifier precision and recall

Ground truth follows the Gate 5.2 audit: all 55 real Arabic pages are genuinely corrupt
(46 previously flagged + 9 false negatives). The 47 pages from F1, F2, F5, F6, and R2 are
healthy.

| Metric | Value |
|---|---|
| Candidate recall on real Arabic book | **55 / 55 = 1.00** |
| `is_corrupt` recall on real Arabic book | **48 / 55 = 0.873** |
| Healthy pages tested | 47 |
| Healthy pages falsely routed | **0** |
| Candidate precision on healthy set | **1.00** |

`is_corrupt` is deliberately stricter than routing: routing may flag a page for review without
declaring its text corrupt. The nine previously missed pages are covered by routing signals
even when `is_corrupt` is false.

### 4.1 The nine previously missed pages

| Page | Characters | Primary signals | `is_corrupt` |
|---|---|---|---|
| 2 | 668 | U+06CC ×21, U+06BE ×5, merged columns | false |
| 3 | 298 | U+06CC ×12, U+06BE ×5 | false |
| 4 | 995 | U+06CC ×39, U+06BE ×9, short tokens 36%, reversed brackets | true |
| 5 | 769 | U+06CC ×28, short tokens 41% | false |
| 7 | 595 | U+06CC ×20, U+06BE ×3, merged columns | false |
| 11 | 733 | short tokens 51%, U+06CC ×17 | true |
| 12 | 789 | U+06CC ×21, short tokens 44% | false |
| 13 | 757 | U+06CC ×24, short tokens 41% | false |
| 15 | 569 | U+06CC ×15, short tokens 35% | false |

Pages 2, 3, 4, 5, 7, 11, 12, 13, 15 are embedded only in this report and the JSON results;
they are not present in application logic.

---

## 5. OCR routing results

| Case | Pages | `needs_review` | OCR candidates | Quality-corrupt | Book status |
|---|---:|---:|---:|---:|---|
| F1 English synthetic | 12 | 0 | 0 | 0 | ready |
| F2 Arabic synthetic (healthy) | 12 | 0 | 0 | 0 | ready |
| F5 tables/figures synthetic | 8 | 0 | 0 | 0 | ready |
| F6 mixed AR/EN synthetic | 10 | 0 | 0 | 0 | ready |
| R1 real Arabic | 55 | 55 | **55** | 48 | needs_review |
| R2 real English | 5 | 0 | 0 | 0 | ready |

- The real Arabic book: **55/55 candidates**, including all 46 previously flagged pages and
  all nine previously missed pages.
- The real English book and all healthy synthetic books: **0 candidates**.
- Because no OCR engine is installed, all 55 candidates report `ocr_state=unavailable` with a
  visible review reason. No OCR text was produced or invented.

---

## 6. Scientific notation preservation

| Input | Evidence/navigation | Search (`search_text`) |
|---|---|---|
| `H₂O` | `H₂O` (unchanged) | `h2o` |
| `x²` | `x²` (unchanged) | `x2` |
| `½` | `½` (unchanged) | NFKC form, searchable |
| `①` | `①` (unchanged) | NFKC form, searchable |
| Arabic presentation forms | normalized to base letters | normalized and folded |
| Latin ligature `ﬁ` | expanded to `fi` | expanded to `fi` |

End-to-end check on an isolated book/page/block:

- Stored `block.text` remained exactly `الماء هو H₂O والطاقة x² والنسبة ½ والرمز ① والمجموع ∑.`
- Searching `H2O` and `x²` both returned the block.
- A claim written with ASCII forms verified against the Unicode evidence with 100% coverage.
- Evidence returned to the client still contained the original codepoints.

---

## 7. Evidence integrity results

| Check | Result |
|---|---|
| Corrupt page 2 is openable for review | yes |
| Corrupt page 2 is eligible evidence | **no** — "Page 2 needs review" |
| Claim linked only to page 2 | `needs_human_review`, blocking |
| Export allowed with that claim | **no** |
| After human correction (`manual`) | eligible |
| Corrected page supports the same claim | `verified`, non-blocking |
| Original text preserved during correction | yes (`raw_text_original`) |
| OCR text silently replacing `raw_text` | never |
| Correction records user/time/audit | yes (`corrected_by`, `corrected_at`, `AuditLog`) |

The review UI shows the rendered page image next to the editable text, keeps OCR text in a
separate read-only block marked unverified, and shows the preserved original extraction.

---

## 8. OCR provider readiness (inspection only)

### 8.1 Current implementation

- Abstraction: `backend/app/integrations/ocr/provider.py`.
- Engine: Tesseract through `subprocess`, not a Python OCR framework.
- Command: `tesseract stdin stdout -l ara+eng --psm 3 tsv`.
- Timeout: 180 seconds per page.
- Language probe: `tesseract --list-langs`.
- If Tesseract or the requested language pack is absent, the provider returns no text and the
  page stays in review. Nothing is fabricated.
- No heavyweight framework was added.

### 8.2 Exact installation requirements (not performed)

1. Install Tesseract 5.x for Windows (UB Mannheim build is the common option).
2. Default install locations:
   - `C:\Program Files\Tesseract-OCR\tesseract.exe`
   - per-user: `C:\Users\<user>\AppData\Local\Programs\Tesseract-OCR\tesseract.exe`
3. Put `tesseract.exe` on `PATH`, or set:
   ```
   TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
   ```
4. Install language data in `C:\Program Files\Tesseract-OCR\tessdata\`:
   - `ara.traineddata` (Arabic)
   - `eng.traineddata` (English)
   Recommended source: `tessdata_fast` (speed) or `tessdata_best` (accuracy).
5. Verify:
   ```
   tesseract --list-langs
   ```
   Both `ara` and `eng` must be listed.
6. Set in `.env`:
   ```
   OCR_PROVIDER=tesseract
   TESSERACT_CMD=tesseract
   TESSERACT_LANGUAGES=ara+eng
   OCR_RENDER_DPI=300
   ```

### 8.3 DPI

- Reading/rendering pipeline: `PAGE_RENDER_DPI=140` (default).
- OCR input: `OCR_RENDER_DPI=300` (new setting, recommended range 200–300).
- OCR candidates are rendered separately at OCR DPI before recognition; the stored 140-DPI
  reading image is not silently reused as OCR input.
- The higher-DPI render is skipped entirely when no engine is installed.

### 8.4 Retries

- Job-level retries are already configured: `JOB_MAX_ATTEMPTS=3`; the worker requeues failed
  jobs until that limit.
- OCR pages record `ocr_state` (`not_candidate`, `ocr_completed`, `unavailable`, `failed`,
  `reviewed`) so a failed page is visible without retrying forever.
- Per-page OCR retry/backoff is not implemented yet; it is listed in next steps.

### 8.5 Storage and comparison

- `book_pages.raw_text`: the PDF text layer used for reading/search/evidence.
- `book_pages.raw_text_original`: the pre-normalization extraction, preserved.
- `book_pages.ocr_text`: OCR output, stored separately; nullable.
- `book_pages.ocr_state`: lifecycle state.
- `book_pages.ocr_confidence`: engine confidence when available.
- `book_pages.ocr_candidate_reason`: why the page was routed.
- Comparison is by explicit UI panels and stored fields; OCR never overwrites `raw_text` for a
  PDF page. A human correction is the only path that changes the evidence text.

### 8.6 Failure surfacing

- API `PageOut` exposes `ocr_candidate`, `ocr_candidate_reason`, `ocr_text`, `ocr_state`,
  `ocr_confidence`, `raw_text`, and `raw_text_original`.
- The review panel shows the candidate reason, an explicit "no OCR engine" message when
  applicable, and OCR text labelled **unverified — not evidence**.
- `review_reason` / `ocr_candidate_reason` remain visible until a human resolves the page.

---

## 9. Regression and validation

Validation ran with `OCR_PROVIDER=none`, `AI_PROVIDER=none`, isolated SQLite and storage.

| Case | Pages | Chars (Gate 5.2 → 5.3) | Blocks (5.2 → 5.3) | Result |
|---|---:|---|---|---|
| F1 English | 12 | 4597 → 4597 | 29 → 29 | unchanged |
| F2 Arabic | 12 | 3879 → 3879 | 29 → 29 | unchanged |
| F5 tables/figures | 8 | 2903 → 2903 | 23 → 23 | unchanged |
| F6 mixed | 10 | 3153 → 3153 | 22 → 22 | unchanged |
| R1 real Arabic | 55 | 48194 → 48219 (+25) | 686 → 686 | unchanged blocks; +25 chars from a notation-preserving normalization difference |
| R2 real English | 5 | 7826 → 7826 | 84 → 84 | unchanged |

Additional checks:

- Long corrupt pages (>1000 chars) remain candidates.
- Short healthy Arabic pages are not corrupt and are not candidates unless flagged for review.
- Mixed Arabic-English healthy pages are not candidates.
- Cross-workspace book read is blocked (`NotFound`); cross-workspace search returns 0 hits.
- Search ground-truth queries on F2 return the expected pages.
- Existing extraction tests, segmentation tests, verification tests, and book tests all pass.

Commands run:

```
backend: python -m ruff check app migrations        -> passed
backend: python -m pytest -q                        -> 69 passed
backend: alembic upgrade head (isolated DB)         -> reached 9a4f2c7d8e10
frontend: npm run build                             -> passed
frontend: npm run lint                              -> passed (existing warnings only)
frontend: npm run test                              -> 9 passed
```

---

## 10. Remaining limitations

1. **No real OCR output.** Accuracy, confidence calibration, and Arabic/English switching
   cannot be measured until Tesseract is installed.
2. **Ground truth is the audit itself.** The real book has no independent human transcription;
   the 55-page label comes from Gate 5.2.
3. **Column-merge detection is Arabic-only and layout-based.** Two columns already flattened
   into one string without a wide gap cannot be detected.
4. **Old rows need reprocessing.** Blocks created before this gate have an empty `search_text`;
   search falls back to raw text until the book is reprocessed.
5. **OCR evidence requires a text correction.** A bare "mark reviewed" is not enough to make an
   OCR-method page eligible; this is deliberate and can be revisited only by explicit policy.
6. **Per-page OCR retry/backoff** is not implemented; only job-level retries exist.

---

## 11. Exact next steps

1. Install Tesseract 5.x and add `C:\Program Files\Tesseract-OCR\` to `PATH`.
2. Place `ara.traineddata` and `eng.traineddata` in `C:\Program Files\Tesseract-OCR\tessdata\`.
3. Run `tesseract --list-langs` and confirm `ara` and `eng`.
4. Set `OCR_PROVIDER=tesseract`, `TESSERACT_LANGUAGES=ara+eng`, `OCR_RENDER_DPI=300`.
5. Reprocess a small sample (3–5 pages) and verify:
   - `ocr_text` is populated and `raw_text` is unchanged;
   - the page remains `needs_review`;
   - evidence verification stays blocked until a human correction.
6. Review and correct the sample, then confirm the page becomes eligible evidence.
7. Add per-page OCR retry telemetry and confidence calibration using real outputs.
8. Only then consider reopening evidence automatically for high-confidence OCR under an explicit,
   documented policy.

---

## 12. Reproduction

Harness files (outside the repository, temporary):

- `%TEMP%\opencode\gate53\run_gate53.py` — six-book isolated pipeline.
- `%TEMP%\opencode\gate53\run_gate53_checks.py` — routing, notation, evidence, isolation checks.
- `%TEMP%\opencode\gate53\make_results.py` — assembles the results JSON.

Outputs:

- `%TEMP%\opencode\gate53\output\pipeline_output.json`
- `%TEMP%\opencode\gate53\output\integrity_checks.json`
- `%TEMP%\opencode\gate53\output\analysis.json`
