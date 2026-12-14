# Gate 5.7 — Real-Book Table, Column and Card Repair Report

- **Date:** 2026-12-09
- **Gate:** 5.7
- **Status:** Complete
- **Verdict:** **PASS**
- **Analysis:** `docs/GATE_5_7_ROOT_CAUSE_ANALYSIS.md`
- **Machine-readable results:** `docs/GATE_5_7_TABLE_COLUMN_REPAIR_RESULTS.json`
- **Isolated harness:** `backend/scripts/gate57_harness.py`
- **Analysis script:** `backend/scripts/gate57_analyze.py`
- **Pipeline:** `pipeline-1.2`, layout JSON `layout-1.1`

---

## 1. Purpose and scope

Gate 5.6 confirmed that the layout engine passed synthetic tests but failed ten
real-book table/column/card checks. Gate 5.7 repairs those structural failures
with reusable geometric rules, adds regression tests, and re-runs the same two
PDFs on an isolated database and storage root.

No presentation, UI, camera, OCR-provider, AI-provider or cloud feature was
changed. Recognition scoring is kept separate from layout scoring.

---

## 2. Inputs and integrity

| Book | Path | SHA-256 before = after |
|---|---|---|
| Arabic | `C:\Users\BAHR-STOR\Documents\AAI\photographic_sensitometry [Autosaved].pdf` | `34eb48fd28c32fff1a7ad7b1f4d49186b143058cdb352a05bfe11db7566c124b` |
| English | `C:\Users\BAHR-STOR\Documents\temp\Photographic Sensitometry - Educational Book.pdf` | `a33ff4e27dfa4a27dd87b6b2502254e479eb0b02f293826d2c9c5463ea54bc79` |

- Both source files were present; both hashes were recomputed after the run and
  were **unchanged**.
- The harness read copies in the isolated temp workspace, never the originals.
- Arabic: 55 pages, all processed. English: 5 pages, all processed.

---

## 3. Environment and migration

| Item | Value |
|---|---|
| Python | project `.venv` (3.13) |
| Database | fresh isolated SQLite file under `%TEMP%\opencode\gate57` |
| Storage | isolated storage root under the same workspace |
| Page render DPI | 140 |
| OCR render DPI | 300 |
| OCR provider | Tesseract `ara+eng` |
| Production data | not read or modified |
| Fresh migration | `alembic upgrade head` → exit 0, head `c4b7e1a9d2f3` |
| `page_layouts` | present; 4 named indexes + 2 autoindexes |

Run time: Arabic 170.7 s (peak 191.3 MB traced), English 3.8 s (peak 7.2 MB).
The Arabic time is OCR-bound; layout analysis is a small fraction of it.

---

## 4. What was repaired

All changes are in `backend/app/integrations/documents/layout.py`:

| Rule | Before | After |
|---|---|---|
| Row formation | every line was its own row | `_row_bands` merges fragments on overlapping baselines before table detection |
| Footer detection | position band + three-space text gaps | content-based `Page N of M` / running-label detection; footer never merges into a table row |
| Cell splitting | each span compared to the previous span | running-right-edge grouping plus repeated-column-edge anchor splits |
| Column support | 2 rows were enough | a column must appear in ~80 % of rows; prose guard rejects sentence runs |
| Minimum table | 2-row numeric fallback | at least 3 rows and a usable grid, otherwise no table |
| Word gutter | wide threshold | `max(page_width × 0.018, 8)` with height and union checks |
| Card grids | no support | `_card_grid` detects ≥3 labelled card columns and `_xy_cut` emits one region per card in RTL order |

The layout JSON version was bumped from `layout-1.0` to `layout-1.1` so repaired
snapshots are distinguishable from Gate 5.6 artifacts.

---

## 5. Target results

The table below is computed from the stored layout snapshots of this run
(`docs/GATE_5_7_TABLE_COLUMN_REPAIR_RESULTS.json`). The operative Arabic layout
is the text-layer snapshot, which is the snapshot used to build content blocks.

| # | Page | Expected | Gate 5.6 observed | Gate 5.7 observed | Result |
|---|---|---|---|---|---|
| 1 | AR 11 | no false table; formula kept | false 3×5 table | 0 tables (text and OCR); formula role present | **Pass** |
| 2 | AR 15 | 8×4 RTL conversion table | 3×5, header missing | 8×4; header `ISO / ASA / DIN / GOST`; `22` … `1600` | **Pass** |
| 3 | AR 41 | three RTL cards, no table | two columns, interleaved, false table | 0 tables; 3 card columns; TOE/STRAIGHT/SHOULDER in separate blocks | **Pass** |
| 4 | EN 1 | 5×3 history table, footer separate | header/rows as paragraphs; footer absorbed | 5×3; header `Year / Milestone / Signi ﬁ cance`; footer role separate | **Pass** |
| 5 | EN 2 | 4×4 standards + 5×3 lab | standards missing; lab 5×6 | (4×4) + (5×3); four headers; `ISO 100/21°` in column 3 | **Pass** |
| 6 | EN 3 | two columns + formulas (control) | correct | no table; two columns; `H = E …` and `D = log …` preserved | **Pass** |
| 7 | EN 4 | 5×3 photometry table | 5×6 with split columns | 5×3; header `Property / Radiometry / Photometry`; footer outside | **Pass** |
| 8 | EN 5 | 5×3 formula table | correct | 5×3; header `Concept / Formula / Units / Notes` | **Pass** |
| 9 | EN 5 | application columns read separately | merged | `Still Photography` and `Medical Radiography` in different blocks | **Pass** |
| 10 | AR 15 | no phantom sidebar column | 5th column from sidebar prose | 4 columns only | **Pass** |

**8/8 evaluated structures pass** (targets 8 and 9 are the same page and the
same check pair; the JSON lists eight target keys). No target that passed in
Gate 5.6 regressed.

Before/after:

```
before: AR11 F  AR15 F  AR41 F  EN1 F  EN2 F  EN3 P  EN4 F  EN5 F
after:  AR11 P  AR15 P  AR41 P  EN1 P  EN2 P  EN3 P  EN4 P  EN5 P
regressions: none
```

The English table inventory this run is exactly: page 1 5×3, page 2 4×4 and
5×3, page 4 5×3, page 5 5×3. No footer row appears inside any table.

---

## 6. Structural details worth recording

- **EN 1** header cells retain the PDF ligature artifacts
  (`Signi ﬁ cance`); this is source text, not a layout change.
- **EN 2** standards table now keeps `ISO 100/21°` as a cell instead of letting
  the `/21` ratio trip page-label logic.
- **AR 41** card headings sit on one baseline carrying three spans; the card
  detector reads that row as three labels and assigns the ragged card bodies to
  the nearest anchor. A guard requires at least three body lines per card, so a
  diagram legend cannot fake a card grid.
- **AR 15** the formula/sidebar beside the table no longer survives the 80 %
  column-support filter, so the grid is 4 columns, not 5.

---

## 7. Evidence and review invariants

| Requirement | Result |
|---|---|
| `raw_text_original` preserved | 55/55 Arabic pages, 5/5 English pages |
| `raw_text` vs `raw_text_original` | never equal; layout writes neither |
| OCR text kept separate | 55/55 Arabic pages have `ocr_text`; 0 English pages |
| `raw_text` == `ocr_text` | 0 pages |
| Arabic review gate | all 55 pages `needs_review` and OCR candidates; book `needs_review` |
| English review gate | none of the 5 pages `needs_review`; book `ready` |
| No auto-promotion | no OCR text promoted; no page became verified evidence |
| Reviewer identity and timestamp | correction recorded `corrected_by` and `corrected_at` on the isolated page |
| Audit events | `page.manual_text` and `page.resolve_review` present with user id, page metadata, timestamps |
| `raw_text_original` after correction | unchanged |
| Source-page references | layout rows keep page and workspace ids |
| Workspace isolation | second account: book detail 404, page detail 404, list total 0, delete 404 |
| Verification rules | unchanged |

The correction test ran only inside the isolated database.

---

## 8. Recognition vs layout

Recognition was **not** re-scored:

- The OCR text of all 55 Arabic pages is byte-identical to the Gate 5.6 snapshot.
- The text extraction of all 5 English pages is byte-identical to Gate 5.6.
- Therefore Gate 5.6's CER/WER values carry forward unchanged.

This gate makes **no** claim that layout repair improved OCR. The English WER
advantage over the Gate 5.4 OCR baseline still comes from preferring the healthy
embedded text layer, not from layout analysis.

---

## 9. Project checks

| Check | Command | Result |
|---|---|---|
| Backend lint | `ruff check app scripts` | pass |
| Backend tests | `pytest -q` | all pass |
| New real-book tests | `test_gate57_real_books.py` | 8 pass |
| New synthetic edge cases | `test_gate57_layout_rules.py` | 4 pass |
| Frontend tests | `npm run test` | 3 files, 9 tests pass |
| Frontend lint | `npm run lint` | pass (pre-existing warnings only) |
| Frontend build | `npm run build` | pass |
| Fresh migration | isolated SQLite | head `c4b7e1a9d2f3`, `page_layouts` present |
| Workspace isolation | API probes | 404 / 0 rows exposed |

Regression coverage added:

- `backend/app/tests/test_gate57_real_books.py` — the ten real failures against
  the exact source PDFs (skips only if the files are absent).
- `backend/app/tests/test_gate57_layout_rules.py` — synthetic touching formula
  cell, multi-baseline row, bottom-of-page table with footer, and a three-card
  grid. These exercise the reusable rules; they do not by themselves justify the
  verdict.

---

## 10. Gate 5.6 vs Gate 5.7

| Item | Gate 5.6 | Gate 5.7 |
|---|---|---|
| Verdict | CONDITIONAL PASS | **PASS** |
| Real-book target structures | 1/8 pass | 8/8 pass |
| False tables on AR 11 / AR 41 | present | removed |
| AR 15 conversion table | 3×5 fragment | 8×4 |
| English tables | missing / split / footer absorbed | correct dimensions and footers separate |
| Card columns | merged | separate |
| Layout engine version | `layout-1.0` | `layout-1.1` |
| Extraction text | baseline | identical |
| Evidence rules | unchanged | unchanged |

---

## 11. Limitations

1. **OCR snapshot.** The Arabic pipeline stores a text-layer layout and an OCR
   layout side by side. The text-layer snapshot is the operative one and now
   produces the 8×4 AR 15 table. The review-only OCR snapshot still fragments
   that table because its token geometry differs; Gate 5.6 also had fragmented
   OCR output for it, so this is not a regression, but it is not repaired.
2. **Recognition is not re-scored.** The identity check proves the inputs to
   recognition did not change; it does not turn the Gate 5.6 recognition numbers
   into a new measurement.
3. **Conservative recall.** Three-row runs with weak column support can remain
   marginal. The rules target the measured failure classes, not every possible
   table style.
4. **Temp artifacts.** Page images are isolated 140-DPI renders and may be
   cleaned; the original PDFs are the durable visual reference.
5. **PowerShell exit code.** pypdf writes `Ignoring wrong pointing object …` to
   stderr, which PowerShell can surface as exit code 1 even when the harness
   writes its snapshot and all downstream checks complete. This is recorded, not
   hidden.

---

## 12. Verdict

**PASS.**

All ten Gate 5.6 real-book layout failure rows are resolved in the operative layout
snapshot, the two original PDFs are unchanged, recognition text is untouched,
Arabic pages remain review-gated, and no verification or workspace rule changed.