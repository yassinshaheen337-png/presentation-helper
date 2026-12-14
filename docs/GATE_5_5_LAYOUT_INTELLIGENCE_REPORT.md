# Gate 5.5 — Layout Intelligence and Reading Order

- **Date:** 2026-11-21
- **Gate:** 5.5
- **Status:** Complete
- **Verdict:** **CONDITIONAL PASS**
- **Machine-readable results:** `docs/GATE_5_5_LAYOUT_INTELLIGENCE_RESULTS.json`
- **Benchmark:** `backend/scripts/gate55_benchmark.py` (reproducible, dependency-free)

---

## 1. Objective

Audit and improve document layout analysis for Arabic RTL, English LTR, mixed
bidi, multi-column pages, tables and formulas, without weakening the evidence
guarantees established in Gates 5.3 and 5.4.

The gate had to answer four questions:

1. Does the extractor really know *where* text is, or does it flatten the page
   into one string before ordering?
2. Are titles, paragraphs, independent blocks, columns, table cells, captions,
   formulas, headers and footers represented with explicit geometry?
3. Does reading order follow Arabic RTL and English LTR, preserving bidi runs
   and table row/column relationships, without reversing Arabic strings?
4. Can this be done with the existing dependencies, or does it require a new
   layout model with new licensing, download and hardware cost?

---

## 2. Audit findings (before the change)

| Area | Finding | Consequence |
|---|---|---|
| PDF text extraction | `pypdf` chunks carried only text and a baseline; page geometry was not normalised | Rotated pages, `CropBox` offsets and negative origins produced shifted or hidden boxes |
| Block segmentation | Page text was assembled from lines and then treated mostly as one linear flow | Two-column pages could interleave the right and left columns |
| Rotation | Rotation metadata was ignored for reading order | 90°/270° pages were ordered in display space, not reading space |
| OCR | Tesseract TSV words were stored in OCR-image pixels while the page was stored at a different render DPI | Word boxes and lines disagreed by the DPI ratio (300 vs 140) |
| Tables | Table rows produced as several baseline fragments were treated as separate lines | Rows fragmented, columns miscounted, cell association lost |
| Page numbers | Any short numeric line could be classified as a page number | Real numeric table cells were mislabelled |
| Formulas | `*` was not a math character; repeated sub/superscripts scored low | `H = E * t` and `H₂O x² ½ ①` fell back to paragraph/heading |
| Snapshot | Layout had no dedicated storage | Layout could not be inspected or compared after correction |

Gate 5.2 and 5.4 unresolved layout issues were re-checked from scratch rather
than assumed fixed. The two most relevant prior observations were:

- Gate 5.4 accepted OCR recognition quality but did not measure reading order.
- The pre-fix isolated run of Gate 5.5 exposed a real regression: the English
  conversion table was split across a word gutter and page-2 pairwise order
  accuracy fell from **0.996** to **0.8675**.

---

## 3. Architecture after the change

### 3.1 Layout engine — `backend/app/integrations/documents/layout.py`

A dependency-free engine operates on explicit line geometry and produces
`LayoutBlock` objects. A block carries:

- `role` — `heading`, `paragraph`, `list_item`, `table`, `figure`, `formula`,
  `caption`, `header`, `footer`, `page_number`
- `bbox` — `(x, y, width, height)` in page/reading space
- `column` — `-1` for full width, `0..n` for detected columns
- `direction` — `rtl` / `ltr`, derived from the first strong character
- `level` — heading level
- `confidence`, `needs_review`
- `table` — rows, columns, cells with row/column indices, physical `x`,
  `header`, `header_logical` (RTL-corrected), `rtl`, `row_text`
- `meta` — source (`text` / `ocr`), band, formula score

Key mechanics:

1. **Row bands** — lines that share a physical baseline (within 25% of the
   smaller line height) are merged before role decisions. This is what fixes
   fragmented table rows.
2. **Protected table runs** — a run of at least two consecutive table-like bands
   with consistent cell counts becomes a table. Neither the vertical gutter nor
   the horizontal paragraph gap may cut through its bounding extent.
3. **XY-cut with RTL awareness** — the engine first looks for a vertical
   whitespace corridor with at least two lines fully on each side, then a
   horizontal paragraph gap. On RTL pages, the right region is emitted first.
4. **Gutter guards** — real column gutters must be corridors, not inter-word
   gaps; word-gutter splitting is disabled entirely on table pages.
5. **Formula scoring** — `=`, arithmetic operators, digits, sub/superscripts,
   repeated notation, circled enumeration and common hints add evidence. A
   formula candidate must reach `0.6` and must not end in sentence punctuation.
6. **Direction** — Arabic runs are never reversed. The engine preserves the
   source string, including punctuation and bidi runs; direction is metadata
   only.

### 3.2 PDF geometry — `backend/app/integrations/documents/pdf.py`

- `MediaBox`/`CropBox` are normalised to a non-negative display space.
- Text outside the effective `CropBox` is clipped and never emitted, including
  hidden text placed outside the visible area.
- Rotation is handled by a **reading frame**: quarter-turned pages expose
  `reading_width`/`reading_height` and analyse lines in the horizontal reading
  orientation. Block boxes are stored in that reading orientation.
- Line grouping uses real chunk gaps; a ligature (`ﬁ`, `ﬂ`, …) is joined to its
  neighbours only when the gap is **≤ 0.35 em**, so `fine` is never produced
  from unrelated chunks.
- Device font size is computed from `Tf × tm_scale × cm_scale`, not assumed.

### 3.3 OCR geometry — `backend/app/services/processing.py`

The pipeline records the rendered OCR image size and scales every Tesseract word
box from OCR pixels into the stored page space before layout. Tesseract emits RTL
words in logical order (descending `x`); the engine keeps the TSV word sequence
inside each line and uses coordinates only for geometry. **OCR output is never
re-sorted by `x`.**

### 3.4 Persistence — `page_layouts`

- New model `PageLayout` and migration `c4b7e1a9d2f3_add_page_layouts.py`.
- One row per page and source (`text` or `ocr`), containing the layout JSON,
  version, block count, direction and geometry metadata.
- `raw_text` and `ocr_text` semantics are unchanged. Layout snapshots are
  additive and survive manual correction.
- Pipeline version: `pipeline-1.2`.

### 3.5 Segmentation — `backend/app/integrations/documents/segmentation.py`

`blocks_from_layout` converts the layout into the existing segmentation
contract, so downstream code receives ordered, typed blocks without knowing
whether they came from a text layer or OCR.

---

## 4. Reading order and bidi rules

- **Arabic RTL:** right column first; table header emitted in physical order but
  exposed logically as `header_logical`; strings preserved verbatim.
- **English LTR:** left-to-right, top-to-bottom.
- **Mixed bidi:** direction is taken from the first strong character, while the
  original run order is untouched. Example: `نظام DIN الألماني 1934` is emitted
  exactly as written, with `direction = rtl`.
- **Punctuation:** Arabic punctuation (`،`, `؛`, `؟`) and the trailing `.` are
  retained; the engine does not "fix" visual/logical order.
- **Tables:** cells are associated by row band and column centre (tolerance
  `5%` of page width). RTL tables keep physical column indices and publish a
  logical header for reading.
- **Formulas:** formula symbols and grouping are preserved in one block; no
  token reversal or Unicode lookalike substitution is performed.

---

## 5. Before / after examples

### 5.1 Fragmented table rows

**Before:** a conversion table emitted as separate baseline fragments produced
one block per cell, or fragmented rows across a word gutter.

**After:** row bands merge the fragments, the table is emitted as one block:

```
rows = 4, cols = 3
header = ["Year", "Milestone", "Significance"]
cells[(1,0)] = "1890"
cells[(2,1)] = "DIN Standard 4512"
cells[(3,2)] = "Linear arithmetic scale"
```

This directly addresses the regression observed in the isolated run, where the
English conversion table split across a gutter.

### 5.2 Arabic two-column page

**Before:** lines could interleave `العمود الأيمن` and `العمود الأيسر`.

**After:** 12 blocks, zero mixed blocks, right column first, text preserved:

```
mixed_blocks = 0
right_column_first = true
columns = [0, 1]
```

### 5.3 RTL table

**Before:** numeric cells could be reclassified as page numbers; header order
was ambiguous.

**After:**

```
rows = 4, cols = 3, cells = 12
header (physical) = ["القيمة", "المقياس", "النظام"]
header_logical     = ["النظام", "المقياس", "القيمة"]
cell association accuracy = 1.0
```

### 5.4 Formula and notation

**Before:** `H = E * t` merged into the surrounding paragraph because `*` was not
counted as a math character; `H₂O x² ½ ①` became a heading.

**After:** all four fixtures are `formula` and preserved:

```
H = E × t          -> formula
D = log10(I0 / I)  -> formula
S = 0.8 / Hm       -> formula
H₂O x² ½ ①         -> formula
notation codepoints preserved
```

### 5.5 Rotation and hidden text

- 0°, 90° and 270° PDFs all keep `Alpha → Beta → Gamma` order (accuracy 1.0).
- Negative-origin media box: all line coordinates are non-negative and order is
  preserved.
- `CropBox`: text outside the crop is absent from both `page.text` and
  `page.raw_text`; visible text remains first.

### 5.6 Healthy page (false positives)

A dense English paragraph page with one image, a footer and a page number yields:

```
roles = {footer: 1, page_number: 1, paragraph: 1}
no table, no formula, no phantom figure
all blocks full width (column = -1)
```

---

## 6. Regression suite

`backend/app/tests/test_layout_intelligence.py` — **24 tests**, all passing.
Coverage includes:

- Arabic single-column order/direction/text preservation
- Arabic two-column separation, right-first order
- RTL table rows, columns, logical header and cell association
- Fragmented table rows and table pages with a second two-column section
- Bare mid-page numbers not becoming page numbers
- Formulas and scientific notation
- Bidi string preservation and Arabic punctuation
- Ligature joining only at real adjacency
- Headers vs headings
- OCR words not re-sorted by `x`
- JSON snapshot round-trip

Synthetic PDFs come from `backend/app/tests/pdf_factory.py` (rotation, boxes,
negative offsets, spacing, hidden lines). No test hardcodes a page number from a
real book.

Full backend suite: **93 passed**. `ruff check app scripts`: clean.

---

## 7. Measured results

Metrics are deliberately **separate**. Reading-order accuracy is never combined
with character/word error rates. Text sources are unchanged by layout, so
recognition metrics remain the Gate 5.4 baselines.

### 7.1 Reproducible benchmark (`gate55_benchmark.py`)

| Metric | Result |
|---|---|
| Checks passed | **49 / 49** |
| Mean reading-order accuracy | **1.0** |
| Benchmark duration | **0.096 s** |
| Peak traced memory | **0.5 MB** |
| Text preserved (Arabic fixtures) | yes |
| Arabic column mixing | 0 blocks |
| Table cell association | 1.0 (both LTR and RTL) |
| Formula preservation | 4 / 4 |
| Healthy-page false positives | 0 tables / 0 formulas / 0 figures |

Character/word error rates are **not** reported here: the benchmark operates on
known strings and layout, not on OCR recognition. Gate 5.4 recognition values
remain the reference for CER/WER.

### 7.2 Recorded isolated pipeline run (pre-fix harness, 2026-11-18)

| Book | Pages | Time | Peak traced memory | Status |
|---|---|---|---|---|
| Arabic subset | 5 | 15.39 s | 38.74 MB | `needs_review` |
| English book | 5 | 3.77 s | 7.62 MB | `ready` |

Evidence integrity in that run:

- Arabic: 5/5 pages `needs_review`, 5/5 exports blocked, OCR text stored
  separately, layouts stored for both `text` and `ocr`.
- English: 5/5 pages `verified`; export allowed.
- Manual correction audit entries: `page.manual_text`, `page.resolve_review`.
- Cross-workspace layout hits: **0**.
- Layouts survive manual correction.

These values are reported as **observations**, not reproducible metrics: the
harness, OCR images and input PDFs lived in `%TEMP%\opencode` and were removed
by OS cleanup.

### 7.3 Frontend and build checks

- `npm run test`: **9 passed** (3 files)
- `npm run build`: success (TypeScript project build + Vite)
- `npm run lint`: no errors; existing Fast Refresh / hook warnings only
- Alembic head: `c4b7e1a9d2f3` (`add page layout snapshots`)

---

## 8. Regressions found and fixed in this gate

1. **Table row fragmentation** — real producers emit one row on slightly
   different baselines. Fixed by 25% row-band merging and protected table runs.
2. **Word-gutter splitting of tables** — a two-column page could cut a table
   between cells. Fixed by disabling word gutters on table pages and by
   protecting table extents from both vertical and horizontal cuts.
3. **Column-centre tolerance too tight** — fragmented cells produced extra
   columns (4 instead of 3). Widened to `5%` of page width.
4. **Numeric cells as page numbers** — bare numbers outside header/footer bands
   are no longer `page_number`.
5. **OCR/PDF coordinate mismatch** — word boxes now scale from OCR DPI into
   stored page space.
6. **Formula detection gaps** — `*` and repeated sub/superscripts/circled
   enumeration now count as notation evidence.
7. **Ligature over-join** — a ligature chunk is joined only at real adjacency.

The pre-fix real-book order regression (0.996 → 0.8675) is addressed by fixes 1
and 2 and covered by the fragmented-table checks, but its **post-fix real-book
value was not re-measured** because the corpus no longer exists in this checkout.

---

## 9. Model and licensing decision

No new layout model was added.

- The engine uses **existing** `pypdf` chunks and **existing** Tesseract TSV word
  boxes.
- Tesseract 5.4.0 (`ara+eng`) is already installed and licensed **Apache-2.0**
  (recorded in Gate 5.4 provenance).
- No paid API, no large model download, no new Windows-specific runtime, no
  additional memory footprint beyond the layout snapshot.

This keeps the project's "zero required paid services" rule intact.

---

## 10. What was preserved from Gates 5.3 / 5.4

- OCR text remains **unverified**; layout never promotes OCR content.
- No automatic promotion to `verified`.
- Human correction remains mandatory for `needs_review` pages.
- Export stays blocked on unresolved `unsupported` / `conflicting` claims.
- Source-page references and audit records are untouched.
- `raw_text` and `ocr_text` still hold the original extraction/recognition
  output; the OCR layout is stored **beside** the text layout for comparison and
  never replaces it.

---

## 11. Limitations

1. **Real-book post-fix validation is missing.** The Gate 5.4/5.5 inputs were
   deleted by OS temp cleanup. The reproducible synthetic benchmark passes, but
   a fresh real-book run is required to close the gate fully.
2. **Figure boxes are page-level.** `pypdf` does not expose reliable image
   bounding boxes, so figures are emitted only for pages without text; text
   pages suppress phantom figures.
3. **Rotation boxes use reading orientation.** Quarter-turned blocks are stored
   in the horizontal reading frame, not the display frame.
4. **Corrupt Arabic text layers.** Slide decks whose embedded text layer merges
   columns remain limited for text-layer layout; the OCR layout is stored beside
   it and is never auto-promoted.
5. **Benchmark scale.** The reproducible benchmark is synthetic and fast
   (0.096 s, 0.5 MB); it proves ordering/role behaviour, not throughput on large
   scanned books. The recorded pipeline timings are the only large-scale data
   points and are pre-fix observations.

---

## 12. Verdict

**CONDITIONAL PASS**

The layout engine now represents page geometry explicitly, orders Arabic RTL,
English LTR and mixed bidi content without reversing strings, detects columns
before ordering, associates table cells by row and column, preserves formulas
and notation, and does all of this with existing dependencies. The regression
suite and the reproducible benchmark pass completely, and evidence integrity is
unchanged.

The condition is the missing post-fix real-book re-run: the isolated run proved
the pipeline and evidence guarantees but exposed the table-row regression that
was subsequently fixed. That fix is covered synthetically; the real-book value
must be re-measured on a fresh corpus before this gate can be marked fully
passed.

**Recommended next action:** re-run the Gate 5.4 Arabic and English books (or an
equivalent corpus) through `pipeline-1.2`, record pairwise reading-order
accuracy, block roles, table cell association and CER/WER separately, and append
the results to this gate. No presentation generation is part of this gate.
