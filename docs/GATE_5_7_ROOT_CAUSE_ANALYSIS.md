# Gate 5.7 — Root-Cause Analysis: Real-Book Table, Column and Card Failures

- **Date:** 2026-12-09
- **Gate:** 5.7
- **Status:** Complete
- **Baseline:** Gate 5.6 (`docs/GATE_5_6_REAL_BOOK_REVALIDATION_REPORT.md`, verdict CONDITIONAL PASS)
- **Engine:** `backend/app/integrations/documents/layout.py`
- **Layout JSON version after repair:** `layout-1.1`

---

## 1. Scope and method

Gate 5.6 re-ran the two original books and recorded ten layout failures while
keeping recognition scoring separate. This analysis answers *why* each failure
happened, using the dumped page geometry (line boxes, span boxes, baselines) of
the exact source PDFs. No page number, coordinate or document title is special
cased; every rule below is geometric or structural and applies to any PDF.

Inputs (unchanged, hashes verified before and after the gate):

| Book | Path | SHA-256 |
|---|---|---|
| Arabic | `C:\Users\BAHR-STOR\Documents\AAI\photographic_sensitometry [Autosaved].pdf` | `34eb48fd28c32fff1a7ad7b1f4d49186b143058cdb352a05bfe11db7566c124b` |
| English | `C:\Users\BAHR-STOR\Documents\temp\Photographic Sensitometry - Educational Book.pdf` | `a33ff4e27dfa4a27dd87b6b2502254e479eb0b02f293826d2c9c5463ea54bc79` |

Measurement notes:

- Arabic pages are landscape slides (720 × 405 pt, body height ≈ 14.4 pt);
  English pages are A4 (595 × 841.9 pt, body height ≈ 11.4–12.6 pt).
- The Arabic text layer is corrupt; layout is computed for both the text
  snapshot and the OCR snapshot. The English book uses its healthy text layer.
- Diagnostics were produced by temporary scripts in the OS temp workspace
  (`gate57/`), reading the same PDFs; no production data was touched.

---

## 2. Failure inventory from Gate 5.6

| # | Page | Expected | Observed in Gate 5.6 |
|---|---|---|---|
| 1 | AR 11 | DIN slide; formula + example row, no table | false 3×5 table |
| 2 | AR 15 | 8×4 conversion table | fragments; detected 3×5 |
| 3 | AR 41 | three RTL cards, no table | two columns; cards interleaved; false table |
| 4 | EN 1 | 5×3 history table, footer separate | header/rows as paragraphs; footer absorbed in 3×4 table |
| 5 | EN 2 | 4×4 standards table + 5×3 lab table | standards missing; lab 5×6 |
| 6 | EN 3 | two procedure columns + formulas | correct (positive control) |
| 7 | EN 4 | 5×3 photometry table | 5×6 with split columns |
| 8 | EN 5 | 5×3 formula table + two application columns | table correct; columns merged |
| 9 | EN 5 | application columns read separately | left/right paragraphs shared blocks |
| 10 | AR 15 | header labels stay columns | phantom 5th column from sidebar prose |

---

## 3. Root causes

### RC-1 — Table rows were treated as one text baseline each

`LineBox` rows from the PDF are not physical table rows. A cell containing a
wrapped description, a year set slightly higher, or a ligature fragment arrives
as a **separate line on a slightly different baseline**. The old pipeline fed
every line straight into table detection, so one physical row produced different
cell counts and no stable column grid.

Evidence: on EN 1 and EN 2 the year/label cells and their wrapped descriptions
differ by a few points of baseline and overlap horizontally; the Arabic tables
show the same fragmentation. On AR 15 the header and four data rows were emitted
as separate paragraph/formula blocks.

Fix: `_row_bands` groups lines that overlap vertically (25 % of the smaller
height) into one physical band before any table reasoning; `_merge_band` then
builds one positioned row. Bands are only merged when they are close
(`≤ 2.5 × body height`) and when consecutive rows overlap horizontally
(`_same_table_band`), so unrelated paragraphs are not glued into a table.

### RC-2 — Footer/running-label text matched the table-row heuristic

`_is_table_row` accepts any line with 3+ spaces between tokens. The English
footer `Photographic Sensitometry Textbook   Page 1 of 5` contains exactly such
gaps, so it was a valid table row. A second, older rule that discarded
everything below 90 % of the page height was also unsafe: a real table near the
bottom would be lost.

Fix: footer detection is now **content-based**, not position-only:

- `_is_footer_text` matches `Page N of M` / `page N / M` captions;
- `_is_running_label` matches a standalone `N / M` page-total token (so a cell
  such as `ISO 100/21°` is not treated as a page label);
- `_row_bands` never merges a footer-ish line into a body row;
- table-run eligibility excludes footer/running labels;
- `_protected_table_lines` and `_xy_cut` use the same exclusions.

The positional band is retained only as a secondary hint; the caption itself is
what decides.

### RC-3 — Cell splitting compared each span only to the previous span

`_line_cells` broke a line when a span started more than a font-relative gap
after the previous span. PDF producers emit overlapping/wrapped fragments, so
overlaps produced false breaks, and a cell ending a few points before the next
column could stay fused.

Evidence: the EN 2 standards row fuses the formula cell and the
`Standard Equivalent` cell (the measured gap is about 3 pt, below the
font-relative threshold). EN 4 shows the same fusion, producing 5×6 instead of
5×3.

Fix:

- `_line_cells` measures gaps against the **running right edge** of the current
  group, not just the last span, so overlaps cannot fabricate breaks.
- When positioned spans exist, the three-space text fallback is never used; the
  renderer inserts those spaces between distant fragments in ordinary prose.
- `_cells_with_anchor_splits` adds a second pass: if a span starts on a
  **repeated column edge** discovered from the rest of the table, the cell is cut
  there even when the whitespace gap is narrow.

### RC-4 — Columns were accepted without enough row support

A prose sidebar beside a table can align with a few rows by accident. The old
column filter kept any anchor seen in two rows, which produced a phantom column
on AR 15 and extra columns on the English tables.

Fix: a column must appear in at least ~80 % of the table's rows
(`minimum = max(2, round(0.8 × rows − 0.4))`). Columns below that support are
dropped and the remaining anchors are remapped. A prose guard also rejects a run
where most cells are long sentences and few contain numbers.

### RC-5 — A two-row numeric fallback manufactured tables

The previous table builder allowed a small numeric run (two rows) to become a
table. That converted the AR 11 formula/example row and the AR 41 card
fragments into false tables.

Fix: `_table_like_run` requires at least **three** rows and `build_table` returns
`None` when the grid cannot be established. A run of formula text plus one
example row is no longer a table.

### RC-6 — Word-gutter threshold was too wide for cards

Two-column detection used a corridor threshold derived from a fraction of the
page width. The AR 41 cards leave narrow but real gaps: measured union corridors
at `x ≈ 253.2 → 271.2` and `x ≈ 475.8 → 490.5` (about 15–18 pt). A threshold in
the 20+ pt range could not see them, and a full-width preamble line blocked the
line-based gutter entirely.

Fix: `_word_gutter` measures corridors over word spans with
`threshold = max(page_width × 0.018, 8.0)`, and requires both sides to be tall
enough to be columns. On AR 41 this exposes the two card gaps.

### RC-7 — Cards are not a whitespace corridor

Even with the narrower threshold, AR 41 cards are rounded panels whose bodies
have ragged edges and whose heading row is a single baseline carrying three
labels. A strict vertical corridor can still be blocked by a full-width preamble
span, so `_xy_cut` never split the card band.

Fix: `_card_grid` detects a **row of at least three short labels separated by
card-sized gaps** (`max(2 × body height, 24)`), each label containing real
words. `_columns_from_anchors` then assigns body lines/fragments to the nearest
card anchor, and `_xy_cut` emits one region per card in RTL order (rightmost
first). Preamble lines above the card row still go through the normal XY-cut.
A guard requires all populated card columns to contain at least three lines, so
a legend row such as `× 2   21°` cannot fake three cards.

---

## 4. Why the previous gate could not patch this

Gate 5.6 deliberately did not change the layout engine: the failures were
structural (row formation and cell geometry), not a threshold tweak. Fixing them
in isolation would have risked:
- losing real tables near the page bottom (position-based footer removal),
- fabricating cells in prose (text-gap fallback),
- turning card fragments into tables (two-row fallback),
- merging sidebars into tables (weak column support).

Gate 5.7 changes the rules together and adds regression tests for each class,
including synthetic edge cases that are *not* used to justify the verdict.

---

## 5. Constraints preserved

- No page number, coordinate, book title or document-specific exception is
  encoded in the engine.
- Recognition text and OCR routing are untouched; layout does not overwrite
  `raw_text_original`, does not promote OCR text, and does not change
  verification eligibility.
- Arabic pages remain `needs_review` candidates.
- Tables are still marked `needs_review` and carry their source geometry.

---

## 6. Result summary

The repaired rules were validated on the same two PDFs with the same hashes.
Detailed before/after results and the final verdict are in
`docs/GATE_5_7_TABLE_COLUMN_REPAIR_REPORT.md` and the machine-readable
`docs/GATE_5_7_TABLE_COLUMN_REPAIR_RESULTS.json`.
