# Gate 5.4 — Real OCR Installation and Accuracy Validation

**Date:** 2026-11-18
**Scope:** Install Tesseract 5.x (Arabic + English), run real OCR on a controlled sample, compare against manually verified ground truth, prove evidence integrity, measure performance, and run regressions.
**Verdict:** **CONDITIONAL PASS** — see section 10.

Machine-readable companion: `docs/GATE_5_4_REAL_OCR_VALIDATION_RESULTS.json`.

---

## 1. Pre-installation inspection

| Item | Result |
|---|---|
| OS | Microsoft Windows NT 10.0.26200.0 |
| Architecture | AMD64 (64-bit) |
| Python | 3.13.15, 64-bit, `backend\.venv\Scripts\python.exe` |
| Existing Tesseract | None on `PATH`; none in Program Files, Program Files (x86), LocalAppData Programs, or LocalAppData |
| `winget` | Available |
| `backend/app.db` | 344,064 bytes (last modified 2026-11-09) |
| Database contents | 0 workspaces, 0 users, 0 books, 0 pages, 0 blocks, 0 jobs, 0 presentations |
| `storage/` | Four folders present, all empty (0 files) |
| Original PDFs | Checksummed before use; never modified |

Source files (read-only):

- `ar_photographic_sensitometry.pdf` — 4,732,450 bytes — SHA256 `34EB48FD28C32FFF1A7AD7B1F4D49186B143058CDB352A05BFE11DB7566C124B`
- `en_photographic_sensitometry.pdf` — 192,336 bytes — SHA256 `A33FF4E27DFA4A27DD87B6B2502254E479EB0B02F293826D2C9C5463EA54BC79`

Production data and original PDFs were not modified.

---

## 2. Installation

**Package:** `UB-Mannheim.TesseractOCR` 5.4.0.20240606 (Apache-2.0), installed via `winget`.
Installer SHA256: `c885fff6998e0608ba4bb8ab51436e1c6775c2bafc2559a19b423e18678b60c9`.

**Executable:** `C:\Program Files\Tesseract-OCR\tesseract.exe`
**Version:** `tesseract v5.4.0.20240606`, `leptonica-1.84.1`, `libjpeg-turbo 3.0.1`, `libpng 1.6.43`, `libtiff 4.6.0`, `zlib 1.3`, `libwebp 1.4.0`, `libopenjp2 2.5.2`.

Language data (official `tessdata_best` repository):

| File | Bytes | SHA256 |
|---|---|---|
| `ara.traineddata` | 12,603,724 | `AB9D157D8E38CA00E7E39C7D5363A5239E053F5B0DBDB3167DDE9D8124335896` |
| `eng.traineddata` | 15,400,601 | `8280AED0782FE27257A68EA10FE7EF324CA0F8D85BD2FD145D1C2B560BCB66BA` |
| `osd.traineddata` | 10,562,727 | `9CF5D576FCC47564F11265841E5CA839001E7E6F38FF7F7AACF46D15A96B00FF` |

`tesseract --tessdata-dir <dir> --list-langs` returns `ara`, `eng`, `osd`.

### Installation issues found and resolved

1. **Program Files tessdata is not writable without elevation.** The official installer ships only English; copying `ara.traineddata` into `C:\Program Files\Tesseract-OCR\tessdata` failed with access denied. Language packs were installed into a per-user directory `C:\Users\BAHR-STOR\AppData\Local\Tesseract-OCR\tessdata`, and the existing provider was given an optional `--tessdata-dir` argument so it can use them.
2. **The per-user tessdata initially lacked Tesseract's `configs` directory.** Because `tsv` is a Tesseract *config file*, not a CLI flag, every OCR call silently returned empty output with `read_params_file: Can't open tsv`. Copying the installed `configs` directory (including `configs/tsv`) into the per-user tessdata fixed TSV output. Any future per-user tessdata setup must include `configs/`.

---

## 3. Configuration

```
OCR_PROVIDER=tesseract
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
TESSERACT_LANGUAGES=ara+eng
TESSERACT_TESSDATA=C:\Users\BAHR-STOR\AppData\Local\Tesseract-OCR\tessdata
OCR_RENDER_DPI=300
```

The provider invokes:

```
tesseract --tessdata-dir <dir> stdin stdout -l ara+eng --psm 3 tsv
```

with a 180-second timeout and the existing job retry policy (`job_max_attempts=3`). Evidence-integrity rules were not changed.

Code touched (directly required by the installation, nothing unrelated):

- `backend/app/core/config.py` — optional `tesseract_tessdata` setting.
- `backend/app/integrations/ocr/provider.py` — pass `--tessdata-dir` when configured; wire the setting through `get_ocr_provider()`.
- `.env` / `.env.example` — live OCR configuration.

---

## 4. Controlled sample

### Arabic book — five required categories

The Arabic source is a 55-page designed slide deck with a corrupted embedded text layer. Five pages were selected by inspecting real per-page content statistics, not assumed:

| Category | Original page | Subset page | Why it qualifies |
|---|---|---|---|
| Clean text-heavy | 11 | 1 | DIN slide: headline plus a short, clean Arabic paragraph |
| Dense Arabic paragraph | 41 | 5 | Three dense card paragraphs plus a subtitle |
| Mixed Arabic/English | 12 | 2 | ISO slide with Latin standards names and Arabic prose |
| Scientific notation / formula | 38 | 4 | Optical-density slide with `D = log10(I0/I)` and `D = 0.0/1.0/2.0` |
| Table / multi-column | 15 | 3 | Right-to-left conversion table with four numeric columns and three rule boxes |

All five categories were found; none had to be documented as missing.

A 5-page subset PDF (`gate54/subset/ar_subset_5pages.pdf`) preserves the original page order `11, 12, 15, 38, 41`, so subset page 1 = original page 11, and so on.

### English book — comparison sample

The real English book contains 5 pages. All five were rendered and OCR-compared. Its text layer is healthy; the pipeline correctly routed **none** of its pages to OCR, which is the desired behaviour (OCR only where needed).

### Page references (visual evidence)

Rendered 150 DPI page images used for manual transcription:

- `gate54/view/ar_p11.png`, `ar_p12.png`, `ar_p15.png`, `ar_p38.png`, `ar_p41.png`
- `gate54/view/en_p01.png` … `en_p05.png`

OCR input images (300 DPI): `gate54/ocr_image/ar_p*.png`, `en_p*.png`.

---

## 5. Ground truth

Ground truth was transcribed by visually inspecting the rendered page images. **The PDF's corrupted text layer was not used as Arabic ground truth.**

Each page's full transcription is stored in `GATE_5_4_REAL_OCR_VALIDATION_RESULTS.json` (`ground_truth.arabic` / `ground_truth.english`). Documented ambiguities per page:

- Page 11: the slide renders `للتوجيد` (likely intended `للتوحيد`); transcribed as rendered.
- Page 12: footer differs from page 11 (`علوم قياس الحساسية الضوئية`).
- Page 15: superscript in `2((DIN-15)/3)` is visually flattened.
- Page 38: nested parentheses and subscripted `I0` / `log10` preserved.
- Page 41: three cards recorded right-to-left; subtitle order recorded as it reads.

---

## 6. Accuracy results

### 6.1 Arabic CER

Two measures are reported. **Strict CER** is order-sensitive and therefore also penalises Tesseract's block/line ordering errors on slide layouts. **Bag-of-chars error rate** isolates glyph recognition from ordering.

| Original page | Category | Reference chars | Strict CER | Bag-of-chars error |
|---|---|---|---|---|
| 11 | Clean text-heavy | 318 | **0.1415** | 0.0818 |
| 12 | Mixed AR/EN | 382 | **0.5602** | 0.3089 |
| 15 | Table/multi-column | 186 | **0.6774** | 0.3763 |
| 38 | Formula/notation | 506 | **0.3024** | 0.0672 |
| 41 | Dense paragraph | 676 | **0.5473** | 0.0814 |
| — | **Mean** | — | **0.4458** | **0.1831** |

Interpretation:

- Clean, text-heavy Arabic is usable as a draft (14% CER).
- Dense Arabic prose contains most glyphs correctly (8% bag error) but line order is frequently reversed, inflating strict CER to 55%.
- Tables and mixed-script pages are the weakest; the conversion table is not reliable without human correction.

### 6.2 English WER

| Page | WER (order-sensitive) | Bag-of-words error | Reading-order LCS | Missing words | Extra words |
|---|---|---|---|---|---|
| 1 | 0.6861 | 0.0359 | 0.6457 | 3 | 5 |
| 2 | 0.9612 | 0.1408 | 0.4757 | 11 | 18 |
| 3 | 0.7525 | 0.0758 | 0.6313 | 2 | 13 |
| 4 | 0.8383 | 0.1737 | 0.6048 | 10 | 19 |
| 5 | 1.0120 | 0.0898 | 0.4192 | 3 | 12 |
| **Mean** | **0.8500** | **0.1032** | **0.5553** | — | — |

The large gap between WER and bag-of-words error shows that recognition itself is good (3.6–17.4% token error), while **reading order is the dominant failure mode**: Tesseract emitted the history table before the page title on page 1, and reordered the summary table on page 5. This matches the visual inspection.

### 6.3 Reading order, paragraphs, columns

- **Reading order:** unreliable on designed slides. English mean LCS ratio 0.555; Arabic paragraph/title order often reversed (page 41 card 2 emitted before the title; page 38 clauses reversed).
- **Paragraph integrity:** individual paragraphs are mostly recoverable, but adjacent blocks bleed together and columns interleave.
- **Column integrity:** poor for the RTL table (page 15) and mixed for three-card layouts (page 41). Values are present but detached from their headers.

### 6.4 Formula and scientific-notation preservation

| Page | Key tokens present | Missing |
|---|---|---|
| ar 11 | `DIN`, `1934`, `3`, `ISO`, `21` | none |
| ar 12 | `ISO`, `ISO 6`, `ISO 5800`, `ASA`, `DIN` | `1987` |
| ar 15 | `25`, `15`, `22`, `50`, `18`, `45`, `1600`, `33`, `1440` | none |
| ar 38 | `0.3`, `2.0`, `1.0`, `100`, `10` | `0.0` (in OCR text) |
| ar 41 | `D-max`, `D-min`, `Gamma` | none |
| en 1 | `1934`, `1960s`, `1987`, `ISO 6` | `1890`, `ISO 5800` |
| en 2 | `100/21`, `21`, `5500`, `3200`, `60` | none |
| en 3 | `E`, `log`, `0.3`, `50` | none |
| en 4 | `Gamma`, `log`, `555`, `380`, `780` | none |
| en 5 | `0.8`, `log`, `0.1` | none |

Numbers and units survive well. Superscript/subscript typography and a few small numeric labels are lost, and logarithmic notation is flattened to plain text.

### 6.5 Missing and hallucinated text

- **Hallucinations:** none observed at paragraph level. Extra tokens were punctuation, broken Latin fragments, or duplicated words caused by block segmentation (e.g. `@aiNormung`, `[SO` for `ISO`).
- **Missing text:** small standalone strings were lost (`1987` on Arabic page 12; `0.0` on page 38; `1890` and `ISO 5800` on English page 1). Everything lost is covered by `needs_review`, so it cannot silently become evidence.

### 6.6 OCR confidence distribution

Mean word confidence across the 10 pages: **74.0–94.9**.

| Page | Mean confidence | Words | 90–100 | 80–90 | 70–80 | 60–70 | 40–60 | 0–40 |
|---|---|---|---|---|---|---|---|---|
| ar 11 | 86.16 | 93 | 73 | 6 | 3 | 3 | 4 | 4 |
| ar 12 | 74.03 | 94 | 44 | 10 | 11 | 7 | 9 | 13 |
| ar 15 | 85.86 | 81 | 57 | 8 | 5 | 2 | 4 | 5 |
| ar 38 | 82.93 | 109 | 76 | 13 | 3 | 2 | 7 | 8 |
| ar 41 | 85.71 | 128 | 94 | 15 | 3 | 4 | 6 | 6 |
| en 1 | 94.92 | 235 | 225 | 3 | 3 | 3 | 1 | 0 |
| en 2 | 88.51 | 231 | 187 | 15 | 2 | 10 | 6 | 11 |
| en 3 | 93.02 | 231 | 208 | 9 | 5 | 3 | 4 | 2 |
| en 4 | 92.66 | 187 | 166 | 8 | 5 | 0 | 6 | 2 |
| en 5 | 92.75 | 192 | 170 | 11 | 5 | 0 | 2 | 4 |

Confidence tracks readability: the mixed-script and table pages have the largest low-confidence tails and the worst CER.

---

## 7. Evidence integrity

The real pipeline was run on the 5-page Arabic subset and the English book with an isolated database and storage. Every required invariant holds for all five OCR pages:

| Check | Result |
|---|---|
| `raw_text` unchanged by OCR | **PASS** — matches fresh extraction on all pages |
| `raw_text_original` preserved | **PASS** — matches fresh extraction on all pages |
| OCR output stored only in `ocr_text` | **PASS** — `ocr_text` differs from `raw_text`; separate column |
| OCR output unverified | **PASS** — `needs_review=true`, `ocr_candidate=true`, `ocr_state=ocr_completed` |
| Page ineligible as evidence | **PASS** — `_page_evidence_state` returns `eligible=false` with "Page N needs review" |
| Export blocked for claims depending only on unreviewed pages | **PASS** — verification status `needs_human_review`, `export_allowed=false` |
| Manual correction records reviewer, timestamp, audit | **PASS** — see below |

Manual correction was executed by invoking the real route handler `correct_page` (the function behind `PATCH /books/{book_id}/pages/{page_number}`) directly against the isolated session, with a real `RequestContext`, `PageCorrection` payload, and `Request` object:

- Reviewer id recorded in `corrected_by`, timestamp in `corrected_at`.
- `needs_review=false`, `ocr_candidate=false`, `ocr_state=reviewed`.
- Audit events written: `page.manual_text` and `page.resolve_review`, both targeting the corrected page and the same user.
- Book status moved to `needs_review` because the other four pages remain unresolved.
- After correction only page 11 became eligible; pages 12, 15, 38, 41 stayed blocked.

The English book's healthy text pages remained eligible and verified, confirming that OCR gating does not over-block normal pages.

**No OCR output was promoted to verified evidence at any point.**

---

## 8. Performance

Measured on this machine with the installed engine (10 pages total).

| Metric | Arabic (5 pages) | English (5 pages) |
|---|---|---|
| Render time per page @300 DPI | 0.199–0.328 s (mean 0.260 s) | 0.383–0.473 s (mean 0.430 s) |
| OCR time per page | 1.875–3.444 s (mean 2.613 s) | 2.226–3.280 s (mean 2.894 s) |
| Tesseract peak working set | 113–122 MB | 155–169 MB |
| Total pipeline time | 14.42 s | 1.51 s |
| Python process peak working set | 41 MB (whole harness) | — |

- Arabic pipeline total includes rendering the 140 DPI reading images, 300 DPI OCR renders, OCR, block/structure rebuilding, and DB writes.
- English pipeline total is low because OCR was correctly skipped.

### Whole-book estimate (ESTIMATE ONLY — not measured)

Using the 5 Arabic sample pages as a proxy for a 55-page book with the same layout mix:

- OCR: ≈ 2.613 s × 55 ≈ **143.7 s**
- 300 DPI rendering: ≈ 0.260 s × 55 ≈ **14.3 s**
- Combined: ≈ **158.1 s** (~2.6 minutes)

This is a labelled extrapolation, not a measurement. Real books vary in page count and complexity, and OCR only runs on routed pages.

---

## 9. Regressions

| Check | Command | Result |
|---|---|---|
| Backend tests | `pytest -q` | **PASS** — 69 passed |
| Backend lint | `ruff check app` | **PASS** — all checks passed |
| Migrations | `alembic upgrade head` (isolated DB) | **PASS** — head `9a4f2c7d8e10` |
| Frontend tests | `npm run test` | **PASS** — 3 files, 9 tests |
| Frontend lint | `npm run lint` | **PASS with warnings** — oxlint warnings only (pre-existing `set-state-in-effect`, Fast Refresh, exhaustive-deps) |
| Frontend build | `npm run build` | **PASS** — 2147 modules, 587 ms |
| Workspace isolation | cross-workspace book lookup + search | **PASS** — lookup blocked, 0 search hits |

No regression was introduced by the OCR configuration change.

---

## 10. Verdict

### CONDITIONAL PASS

**What passed**

- Tesseract 5.4.0 with `ara+eng` is installed, verified, and runs through the real application pipeline.
- Evidence integrity is intact end-to-end: OCR never overwrites `raw_text`/`raw_text_original`, stays in `ocr_text`, stays unverified, remains ineligible, blocks export, and manual correction records reviewer, timestamp, and audit events.
- The pipeline only OCRs pages that need it; healthy English pages were not re-OCR'd.
- All regressions pass.
- Clean Arabic text-heavy pages and English content are usable as review drafts.

**Conditions**

1. **OCR output must remain a draft.** Arabic CER is high on table/multi-column (0.677) and mixed-script (0.560) pages; it must never bypass `needs_review`.
2. **Reading order requires human correction.** Tesseract's block order is unreliable on designed slides (English mean LCS 0.555), so blocks and columns must be reviewed, not trusted.
3. **Tables are the weakest case.** Numeric values survive, but headers detach; table-heavy Arabic pages need manual reconstruction.
4. **Any deployment using a per-user tessdata directory must include `configs/`** (especially `configs/tsv`), otherwise OCR silently returns empty text.

**Failures**

- High strict Arabic CER on pages 12 and 15.
- Unreliable block reading order on slide layouts.
- Silent empty OCR when `configs/tsv` was missing (diagnosed and fixed).

**Limitations**

- Ground truth was transcribed by visual inspection of rendered images, not by a second independent human expert; ambiguous ligatures are documented per page.
- Only one designed Arabic slide deck and one short English book were tested. Results do not generalise to scanned print books.
- No grid-level table alignment metric was computed; table quality is reported through CER, token presence, and manual inspection.
- The 55-page performance figure is an estimate, not a measurement.
- The subset pipeline reports page numbers 1–5; the mapping to original pages 11, 12, 15, 38, 41 is recorded in the results JSON.

---

## 11. Artifacts

| Artifact | Location |
|---|---|
| Full results JSON | `docs/GATE_5_4_REAL_OCR_VALIDATION_RESULTS.json` |
| View images (150 DPI) | `C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\gate54\view` |
| OCR input images (300 DPI) | `C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\gate54\ocr_image` |
| 5-page subset PDF | `C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\gate54\subset\ar_subset_5pages.pdf` |
| Raw OCR output | `C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\gate54\ocr_output.json` |
| Metrics | `C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\gate54\metrics.json` |
| Pipeline/evidence results | `C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\gate54\pipeline\pipeline_results.json` |

No presentation was generated. Work stopped at report + verdict.
