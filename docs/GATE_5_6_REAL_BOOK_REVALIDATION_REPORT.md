# Gate 5.6 — Real-Book Revalidation After Layout Intelligence

- **Date:** 2026-12-09
- **Gate:** 5.6
- **Status:** Complete
- **Verdict:** **CONDITIONAL PASS**
- **Machine-readable results:** `docs/GATE_5_6_REAL_BOOK_REVALIDATION_RESULTS.json`
- **Isolated harness:** `backend/scripts/gate56_harness.py` (raw snapshot in the OS temp workspace)
- **Pipeline under test:** `pipeline-1.2` (`layout-1.0`)

---

## 1. Purpose

Gate 5.5 passed 49/49 synthetic layout checks but could not re-run the original
books because the temporary corpus had been deleted. This gate restores the
original inputs, runs them through the current pipeline on an isolated database
and storage root, and measures whether the real books actually behave as the
synthetic tests suggested.

This was a validation gate. No layout algorithm was changed. The real-book
table/column regressions are documented rather than patched, because a correct
fix requires structural table-row work, not a smallest-change tweak.

---

## 2. Input availability and integrity

Both original books were present at the known paths. No substitute was
downloaded and no synthetic fixture replaced either book.

| Book | Path | Bytes | SHA-256 (before and after) | Pages |
|---|---|---|---|---|
| Arabic | `C:\Users\BAHR-STOR\Documents\AAI\photographic_sensitometry [Autosaved].pdf` | 4,732,450 | `34eb48fd28c32fff1a7ad7b1f4d49186b143058cdb352a05bfe11db7566c124b` | 55 |
| English | `C:\Users\BAHR-STOR\Documents\temp\Photographic Sensitometry - Educational Book.pdf` | 192,336 | `a33ff4e27dfa4a27dd87b6b2502254e479eb0b02f293826d2c9c5463ea54bc79` | 5 |

- The hashes match the Gate 5.4 provenance exactly.
- Both hashes were recomputed after processing and were **unchanged**.
- The pipeline read copies in the isolated temp workspace, never the originals.
- Arabic page count is 55 (all tested). English page count is 5 (all tested).

---

## 3. Environment and configuration

| Item | Value |
|---|---|
| OS | Windows, AMD64 |
| Python | 3.13.15 (64-bit, project `.venv`) |
| Database | fresh isolated SQLite file under `%TEMP%\opencode\gate56` |
| Storage | isolated `storage` root under the same temp workspace |
| Page render DPI | 140 |
| OCR render DPI | 300 |
| OCR provider | Tesseract 5.4.0.20240606, provider available |
| OCR languages | `ara+eng` (custom tessdata: `C:\Users\BAHR-STOR\AppData\Local\Tesseract-OCR\tessdata`) |
| AI provider | `none` |
| Pipeline version | `pipeline-1.2` |
| Migration head | `c4b7e1a9d2f3` |
| Production data | not read or modified |

Fresh-database migration check:

```
alembic upgrade head  -> exit 0 (2.684 s)
alembic_version        -> c4b7e1a9d2f3
page_layouts present   -> true
indexes                -> 4 named + 2 autoindexes
```

The production `backend/app.db` was not used. The correction test below was
performed only inside the isolated database.

---

## 4. Pipeline run

| Book | Status | Pages | Extraction | OCR text | Layouts | Time | Peak traced memory |
|---|---|---|---|---|---|---|---|
| Arabic | `needs_review` | 55 | 55/55 text layer (corrupt) | 55/55 pages | 110 rows (55 text + 55 OCR) | 196.17 s | 190.92 MB |
| English | `ready` | 5 | 5/5 text layer | 0/5 pages | 5 rows (text only) | 4.15 s | 7.23 MB |

- Arabic: every page was an OCR candidate and every page remained
  `needs_review`. OCR output was stored separately for comparison, and both
  text and OCR layout snapshots were persisted.
- English: healthy text extraction was **not** replaced by OCR. No page was an
  OCR candidate, no OCR text was stored, and the book completed as `ready`.
- Block roles in the stored text layouts:
  - Arabic: paragraph 392, heading 172, footer 75, formula 32, table 16,
    page number 9, list item 3, header 1.
  - English: paragraph 51, heading 21, list item 7, formula 6, table 4,
    footer 4.

Peak memory is Python `tracemalloc` only; rendering and Tesseract subprocess
memory are not included.

---

## 5. Measurements (kept separate)

### 5.1 Method

- **CER:** character edit distance against the Gate 5.4 manual ground truth,
  whitespace and bidi marks removed.
- **WER:** word edit distance against the same ground truth.
- **Reading order:** LCS of the GT word sequence against the hypothesis word
  sequence, divided by GT word count. Raw and layout sequences come from the
  same source text, so this isolates ordering.
- **Block classification / columns / tables / formulas:** page-level labels and
  table structures transcribed manually from the Gate 5.4 ground truth and the
  rendered pages.
- Recognition is never combined with reading order. Layout cannot change the
  recognised characters; it can only change their sequence.

### 5.2 Recognition (direct measurement)

**Arabic OCR (5 Gate 5.4 pages):**

| Page | Category | CER this run | Gate 5.4 recorded CER |
|---|---|---|---|
| 11 | clean text-heavy | 0.4498 | 0.1415 |
| 12 | mixed Arabic/English | 0.6772 | 0.5602 |
| 15 | table / multi-column | 0.7508 | 0.6774 |
| 38 | formula / notation | 0.3882 | 0.3024 |
| 41 | dense Arabic paragraph | 0.6190 | 0.5473 |
| **Mean** | | **0.5770** | **0.4458** |

This is **not** an improvement. The difference is largely methodological: Gate
5.4 scored against a smaller reference subset (e.g. 318 reference characters on
page 11 versus 422 here), while this run uses the full GT text. Recognition
text is unchanged by layout, so no layout claim is made from these values.

**English text layer (5 pages):**

| Page | WER this run | Gate 5.4 recorded WER (OCR) |
|---|---|---|
| 1 | 0.2747 | 0.6861 |
| 2 | 0.2510 | 0.9612 |
| 3 | 0.2594 | 0.7525 |
| 4 | 0.1295 | 0.8383 |
| 5 | 0.4365 | 1.0120 |
| **Mean** | **0.2149** | **0.8500** |

The English gain is real but comes from preferring the healthy embedded text
layer over OCR, not from layout analysis. It is therefore a pipeline-path
result, not a layout improvement.

### 5.3 Reading order (direct same-source comparison)

**English — raw text order vs layout order:**

| Page | Raw LCS | Layout LCS | Delta |
|---|---|---|---|
| 1 | 0.8455 | 0.8584 | +0.0129 |
| 2 | 0.8661 | 0.8619 | **−0.0042** |
| 3 | 0.8661 | 0.9833 | +0.1172 |
| 4 | 0.9326 | 0.9689 | +0.0363 |
| 5 | 0.7563 | 0.8122 | +0.0559 |
| **Mean** | **0.8533** | **0.8969** | **+0.0436** |

English layout order improves overall, mainly on the procedural and formula
pages. Page 2, which contains the conversion/standards table, is slightly
**worse**; its table is still fragmented. This is the same page class as the
Gate 5.5 regression, and on the real book it is not fixed.

**Arabic — raw Tesseract order vs OCR layout order:**

| Page | Category | Raw OCR LCS | Layout OCR LCS | Delta |
|---|---|---|---|---|
| 11 | clean text-heavy | 0.6444 | 0.2444 | **−0.4000** |
| 12 | mixed script | 0.3776 | 0.4388 | +0.0612 |
| 15 | table / multi-column | 0.3452 | 0.3095 | −0.0357 |
| 38 | formula / notation | 0.6917 | 0.7500 | +0.0583 |
| 41 | dense paragraph / cards | 0.4697 | 0.2500 | **−0.2197** |
| **Mean** | | **0.5057** | **0.3985** | **−0.1072** |

Arabic layout order is **worse on average**. Page 11 falls sharply because the
formula and example row were grouped into a false table; page 41 falls because
three prose cards were not resolved as columns and the OCR layout created a
false table. Pages 12 and 38 improve modestly.

For the Arabic text layer, layout order equals the raw order on pages 12, 15
and 41, falls on page 11 (0.5333 → 0.5222) and page 38 (0.4583 → 0.2750). The
text layer itself is corrupt on many pages, so these values describe ordering
of damaged text, not recognition quality.

### 5.4 Block classification (page-level)

| Page | Expected structure | Observed | Result |
|---|---|---|---|
| AR 11 | heading, formula, paragraphs, footer; no table | false 3×5 table built from formula + example row | Fail |
| AR 12 | heading, formula, mixed paragraphs, footer; no table | roles correct; OCR text still garbled | Partial |
| AR 15 | conversion table (8×4) | table split into paragraph/formula/table fragments; detected 3×5 | Fail |
| AR 38 | formulas and notation | 5 formula blocks in text layout; 4 in OCR layout | Partial |
| AR 41 | three-card paragraph layout | two column indices, card text interleaved; false table in OCR layout | Fail |
| EN 1 | history table (5×3) | header + first rows as paragraphs; last two rows + footer as 3×4 table | Fail |
| EN 2 | standards table (4×4) + lab table (5×3) | standards table missing; lab table 5×6 with split columns | Fail |
| EN 3 | two procedure columns, formulas | columns 0/1 detected; formulas preserved | Pass |
| EN 4 | photometry table (5×3) | detected 5×6 with split cells | Partial |
| EN 5 | formula summary table (5×3) + two columns | table 5×3 correct; application columns merged | Partial |

### 5.5 Column integrity

| Page | Expected | Observed | Result |
|---|---|---|---|
| AR 41 | three visual cards (right → left) | only columns 0/1; heading fragments alternate | Fail |
| EN 1 | two cards `Practical Definition` / `Core Relationship` | no split; left and right text share paragraph blocks | Fail |
| EN 3 | two procedural columns | columns 0/1 correctly detected | Pass |
| EN 5 | two application columns | no split; text from both columns merged | Fail |

### 5.6 Table cell/header association

Association is exact `(row, col)` matching only when detected dimensions match
the labelled table; otherwise it is reported as 0 with the dimension mismatch.
`Cell recall` is the fraction of expected cell values present anywhere in a
detected table.

| Book / page | Table | Expected | Detected | Association | Cell recall |
|---|---|---|---|---|---|
| AR 15 | conversion | 8×4 | 3×5 | 0.0 (dimension mismatch) | 0.50 |
| EN 1 | history | 5×3 | 3×4 | 0.0 (dimension mismatch) | 0.33 |
| EN 2 | standards | 4×4 | none | 0.0 (no table) | 0.00 |
| EN 2 | lab conditions | 5×3 | 5×6 | 0.0 (dimension mismatch) | 0.73 |
| EN 4 | photometry | 5×3 | 5×6 | 0.0 (dimension mismatch) | 0.67 |
| EN 5 | formulas | 5×3 | 5×3 | 0.60 (9/15 exact; rows/columns aligned) | 0.67 |

The English formula table is structurally detected (5×3). Its 0.60 exact score
is caused by LaTeX tokenisation differences (`\times`, `\log_{10}`) in seven
cells, not by row/column misplacement. For every other table, the problem is
structural: missing header, wrong dimensions, missing table, or footer absorbed
into the table.

### 5.7 Formula and scientific notation preservation

- English page 3: `H = E x t (lux-seconds)` and `D = log 10 ( I 0 / I )` are
  preserved as formula blocks.
- English page 5: formula table cells retain `$H = E \times t$`,
  `$D = \log_{10}(I_0 / I)$`, `$\gamma = \Delta D / \Delta \log_{10} H$`,
  `$S = 0.8 / H_m$`. The rows/columns are correct; exact string association is
  9/15 because of LaTeX command spelling.
- Arabic page 38: the text layer is corrupt (`D = 0.0`, `log 10 (1/1)`, private
  use characters). The OCR layout recovers the `D=1.0`, `D=2.0` labels and
  `log10(10/1)`, `l0g10(100/1)` but the strings remain partly illegible.
  Formula preservation on Arabic is therefore **partial and not trustworthy
  without review**.

### 5.8 False layout detection on healthy documents

- AR 11: one false table on a page that contains no table (formula + example).
- AR 41 OCR layout: one false 4×3 table built from three prose cards.
- EN 2: 3 standards-table rows were emitted as `formula` blocks because the
  table itself was not detected.
- EN 3 (healthy page): no false table, no false figure, formulas correct.
- No phantom figures were emitted on text pages.

### 5.9 OCR routing

| Check | Arabic | English |
|---|---|---|
| OCR candidate pages | 55/55 | 0/5 |
| OCR text stored | 55/55 | 0/5 |
| Pages needing review | 55/55 | 0/5 |
| Book status | `needs_review` | `ready` |

Routing matches the design: the Arabic embedded layer is corrupt, so all pages
are OCR candidates and stay review-gated; the English text layer is healthy, so
OCR is correctly skipped. No false-negative OCR routing was observed.

---

## 6. Representative page observations

Full extracted text, OCR text, block roles and bboxes are in the results JSON.
Page images are the isolated 140-DPI renders under the temp storage; the
original PDFs remain the visual reference.

### Arabic page 11 — clean text-heavy (Gate 5.4 problem page)

- Extracted text: 253 characters, corrupt Arabic presentation forms.
- OCR: separate 308-character draft.
- Roles (text layout): 3 heading, 4 paragraph, 1 table, 1 footer.
- Formula `DIN = 18 + 10·log10(S)` was emitted, but the formula and the
  example row (`×2`, `21°`, `1934`) were grouped into a **false 3×5 table**
  with bbox `[90.0, 256.8, 608.4, 67.4]`.
- Reading order: raw 0.6444 → layout 0.2444.
- Human correction required: yes (all Arabic pages remain review-gated).

### Arabic page 12 — mixed Arabic/English

- Roles (text layout): 5 heading, 7 paragraph, 1 formula, 1 footer.
- Mixed-script lines are emitted in source order; layout order equals raw text
  order (0.5714). OCR layout improves from 0.3776 to 0.4388.
- OCR still garbles mixed lines (`Ji: 3 gall`, `jLeldiStandardization`).
- Human correction required: yes.

### Arabic page 15 — table / multi-column (Gate 5.4 problem page)

- The conversion table is split:
  - header row becomes a paragraph (`ISO ASA DIN GOST قواعد التحويل`),
  - early rows become paragraph/formula blocks,
  - only three numeric rows become a **3×5** table with an empty header.
- Text layout LCS 0.4881; OCR layout 0.3095.
- Expected 8×4 table; association 0.0; cell recall 0.50.
- Human correction required: yes.

### Arabic page 38 — formula / notation (Gate 5.4 problem page)

- Text layout: 19 blocks, 5 formula blocks (`D = 0.0`, `D = 1.0`, `D = 2.0`,
  `log 10 (...)`). The surrounding text layer is corrupt.
- OCR layout: 16 blocks, 4 formula blocks; D labels recovered but formula text
  is partly illegible.
- OCR reading order improves from 0.6917 to 0.7500.
- Human correction required: yes.

### Arabic page 41 — dense paragraph / three cards (Gate 5.4 problem page)

- Text layout: 15 blocks, columns 0/1 only; the three visual cards are not
  separated. Reading order falls from 0.4697 to 0.2500.
- OCR layout: 13 blocks including a **false 4×3 table** built from the card
  prose.
- Human correction required: yes.

### English page 1 — history table

- Header `Year Milestone Significance` is a paragraph block, not a table
  header.
- Rows 1890 and 1934 are paragraph blocks. Only 1960s/1987 plus the footer form
  a 3×4 table (`bbox [51.0, 717.6, 510.4, 86.4]`), so the footer is inside the
  table.
- Reading order: 0.8455 → 0.8584.
- Review required: no (page is `ready`), but the table is wrong.

### English page 2 — conversion / standards table (Gate 5.4 problem page)

- The standards table is **not detected**. Its rows are emitted as
  formula/paragraph blocks, which also creates three false `formula` roles.
- The lab-conditions table is detected as 5×6 instead of 5×3, splitting
  specification and tolerance cells into extra columns.
- Reading order: 0.8661 → 0.8619 (slightly worse), consistent with the table
  regression still being present.
- Review required: no, but the table is wrong.

### English page 3 — procedural columns / formulas

- Columns 0/1 correctly separate `1. Preparation`, `2. Film Exposure`,
  `3. Development`, `4. Measurement`.
- `H = E x t` and `D = log 10 ( I 0 / I )` are formula blocks.
- Reading order: 0.8661 → 0.9833. No false table or figure.

### English page 4 — photometry table

- Table detected as 5×6 with split cells instead of 5×3.
- Reading order: 0.9326 → 0.9689.

### English page 5 — formula table / application columns

- Formula summary table is correctly 5×3 with header
  `Concept | Formula | Units / Notes`.
- The two application columns are not split; left and right text share
  paragraph blocks.
- Reading order: 0.7563 → 0.8122.

---

## 7. Evidence integrity

All checks were re-run on the isolated database.

| Requirement | Result |
|---|---|
| `raw_text` unchanged for healthy pages | yes; English `raw_text` remains the pipeline extraction output and OCR never replaced it. Layout writes only `page_layouts`. |
| `raw_text_original` preserved | 55/55 Arabic, 5/5 English non-empty. `raw_text` is the normalised/ordered extraction and differs from `raw_text_original` by design; the untouched extraction is retained in the latter. |
| OCR stays in `ocr_text` | 55 Arabic pages with OCR text; 0 pages where `raw_text == ocr_text` |
| OCR remains unverified | all 55 Arabic pages `needs_review`; book status `needs_review` |
| No automatic promotion | verification probe on an ineligible OCR/review page returned `needs_human_review` with `blocking = True` |
| Review pages ineligible as evidence | probe explanation: “All linked evidence pages are flagged for review, contain OCR text, or have no reliable text layer…”; claim not verified |
| Manual correction required | all Arabic pages remain review-gated; no OCR promotion occurred |
| Reviewer identity and timestamp | correction on isolated Arabic page 1 recorded `corrected_by` and `corrected_at` (`2026-12-09T00:13:05`) |
| Audit events intact | `page.manual_text` and `page.resolve_review` present with user id, timestamp, page metadata; upload audit `book.upload_pdf` present |
| `raw_text_original` survives correction | true; the correction changed `raw_text` only |
| Layouts survive correction | 110 Arabic layout rows still present after correction |
| Source-page references | 0 content-block page mismatches; 0 layout page-id mismatches; 0 layout workspace mismatches |
| Workspace isolation | second account: book detail 404, page detail 404, list total 0, delete 404 |
| Pipeline versions | Arabic `pipeline-1.2`; English `pipeline-1.2` |

The correction test used only the isolated database. Production data and the
original PDFs were untouched.

---

## 8. Regression and project checks

| Check | Command | Exit | Result |
|---|---|---|---|
| Backend tests | `.venv\Scripts\python.exe -m pytest -q` | 0 | 93 passed |
| Backend lint | `.venv\Scripts\python.exe -m ruff check app scripts` | 0 | All checks passed |
| Frontend tests | `npm run test` | 0 | 3 files, 9 tests passed |
| Frontend lint | `npm run lint` | 0 | no errors; existing hook/Fast-Refresh warnings |
| Frontend build | `npm run build` | 0 | success (499.43 kB JS, 34.33 kB CSS) |
| Alembic fresh DB | `alembic upgrade head` on temp SQLite | 0 | head `c4b7e1a9d2f3`, `page_layouts` present |
| Workspace isolation | API probes | — | 404 / 0 rows exposed |

No unrelated issue was changed. The only generated files are the harness script,
the documented layout rows in the isolated database, and the two deliverables.

---

## 9. Performance

| Metric | Arabic (55 pages) | English (5 pages) |
|---|---|---|
| End-to-end processing | 196.17 s | 4.15 s |
| Peak traced Python memory | 190.92 MB | 7.23 MB |
| Layout rows stored | 110 | 5 |

Arabic includes 300-DPI OCR on all 55 pages. English uses text extraction only.
The Arabic time is dominated by rendering + Tesseract subprocesses; the traced
peak excludes subprocess memory.

---

## 10. Regressions and findings

### Open — real-book table detection (high)

Real tables with wrapped cells and multi-line rows are still fragmented:

- English page 2 standards table: not detected.
- English page 1 history table: starts at the last two rows; footer absorbed.
- English page 2 lab table and page 4 photometry table: 5×6 instead of 5×3.
- Arabic page 15 conversion table: 3×5 instead of 8×4; header and four rows
  missing.

Synthetic Gate 5.5 row-band tests covered single-baseline fragments, not wrapped
multi-line cells. This is the real-book regression that Gate 5.5 could not
measure. It remains open.

### Open — false table detection (medium)

- Arabic page 11: formula + example row became a 3×5 table.
- Arabic page 41 OCR layout: three prose cards became a 4×3 table.

### Open — card/column layouts (medium)

- Arabic page 41: three cards not separated.
- English page 1 and page 5: two-card sections merged into paragraph blocks.
- English page 3 is the counter-example where column detection works.

### Arabic layout order regression (medium)

Mean OCR layout LCS falls from 0.5057 to 0.3985. The largest drops are on pages
where a false table or unresolved card layout changes block order (11 and 41).
Pages 12 and 38 improve slightly.

### No evidence-integrity regression

No OCR text was promoted, no review page became verified evidence, no source
reference broke, and workspace isolation held.

---

## 11. Limitations

1. **Recognition comparison is not like-for-like.** Gate 5.4 used a smaller GT
   reference subset; this run uses the full transcription. Arabic CER values
   are therefore higher and must not be read as a recognition regression.
2. **Reading-order LCS is a proxy.** It compares a linear word sequence, not a
   human pairwise block judgement. It can understate correct table cell order
   and overstate damage when words repeat.
3. **Table association is strict.** Dimension mismatches score 0 and are
   explained; the English page 5 exact score of 0.60 is caused by LaTeX
   tokenisation, not misplacement.
4. **No engine fix was attempted.** A correct table-row fix needs multi-line
   row grouping and cell spanning; a minimal tweak risks new false tables. The
   gate records the regression instead of shipping a speculative change.
5. **Page images are temp artifacts.** The 140-DPI renders live in the isolated
   temp storage and may be cleaned later; the original PDFs are the durable
   visual reference.
6. **The correction/audit test was applied to one isolated page only.** It
   proves the audit path, not a full human review workflow.

---

## 12. Verdict

**CONDITIONAL PASS**

The real books now run end-to-end on `pipeline-1.2`, and every evidence rule
survived: Arabic stays `needs_review` with separate OCR and dual layouts,
English stays `ready` with text-only extraction, the original hashes are
unchanged, corrections are audited with reviewer identity and timestamp, and
workspace isolation holds.

The layout intelligence itself is only a partial real-book success. English
text-page reading order improves (mean LCS 0.8533 → 0.8969), but the English
conversion/standards table is still missing and the history table still starts
late. Arabic OCR reading order falls on average, driven by false tables and
unresolved card columns. Table cell/header association is 0 for every table
except the structurally correct English formula table (0.60 exact, rows/columns
aligned).

Gate 5.5's synthetic pass is therefore not sufficient evidence that the table
regression is fixed on the real English book. It is **not** fixed. The condition
for a full pass is a targeted real-book table/column correction, followed by a
repeat of this harness with the same hashes.

**Recommendation:** keep Gate 5.5 closed as CONDITIONAL PASS, treat this gate as
the required real-book baseline, and schedule a focused table/column fix gate
before relying on table presentation or claiming layout readiness for the
English book.
