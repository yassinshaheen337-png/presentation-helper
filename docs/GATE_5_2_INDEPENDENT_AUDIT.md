# Gate 5.2 — Independent Verification Audit

**Status:** audit complete; no application code, schema, migration, fixture, ground truth, or prior report was modified.
**Audit date:** 2026-11-14
**Report under audit:** [`docs/EXTRACTION_REMEDIATION_REPORT.md`](EXTRACTION_REMEDIATION_REPORT.md)
**Machine-readable claim set:** [`docs/EXTRACTION_REMEDIATION_RESULTS.json`](EXTRACTION_REMEDIATION_RESULTS.json)
**Baseline:** [`docs/EXTRACTION_VALIDATION_REPORT.md`](EXTRACTION_VALIDATION_REPORT.md)

All audit scripts and isolated databases live under
`C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\gate52_audit\`.
The previously produced Gate 5.1 artifacts in
`...\extraction-gate\output\` were copied before any re-scoring; the originals are intact.

---

## 1. Verdict

### 1.1 Does Gate 5.2 pass as defined?

**Yes, on the gate's own stated criteria.** All five `gate_checks` are true, and the
synthetic WER/CER/reading-order/page-mapping values are reproducible from
`output_remediated/pipeline_output.json` with an independent implementation.

### 1.2 Is Gate 5.2 a general extraction-quality guarantee?

**No.** The gate is a narrow synthetic-fixture gate plus weak "honesty" checks on the
real books. Independent testing found material failures outside the fixtures
(rotated content, negative-y transforms, multi-column layouts, mixed logical/visual
chunks, visual-order Latin runs, formulas, brackets) and a real false-negative in the
real Arabic classification (the 9 unflagged pages are not usable).

### 1.3 Is it safe to proceed to OCR?

**Conditionally yes — for the OCR phase only.** The correct next step is OCR/manual
review of the corrupt Arabic pages. It is **not** safe to treat the current Arabic text
layer as usable evidence, and it is **not** safe to rely on the current quality flag as
the OCR routing signal. The OCR phase must:

1. Route **every** `needs_review` page **and** the 9 unflagged corrupt pages
   `[2, 3, 4, 5, 7, 11, 12, 13, 15]` to OCR or manual review.
   Today OCR is only invoked when a page has fewer than 40 characters; all 9 unflagged
   pages (and most flagged pages) have 281–1161 characters, so they are never OCR'd.
2. Add source-defect signals that the current classifier lacks: U+06CC / U+06BE
   substitutions, short-token fragmentation, and multi-column line interleaving.
3. Keep Arabic text-layer content out of "verified" evidence until OCR/manual text is
   attached to an openable page image.
4. Add producer-general reading-order tests and either fix rotated/multi-column
   handling or explicitly declare those producers unsupported.

---

## 2. Claim-by-claim verification

| # | Claim in remediation report | Reported | Independent result | Status |
|---|---|---|---|---|
| 1 | Every synthetic threshold passes | all true | reproduced | VERIFIED |
| 2 | F1 English WER | 0.0051 | 0.0051 (per-page 0.0–0.0339) | VERIFIED |
| 3 | F2 Arabic CER | 0.0014 | 0.0014 whitespace-free; **0.0038 with spaces** | VERIFIED WITH CAVEAT |
| 4 | F5 tables/figures WER | 0.0 | 0.0 | VERIFIED |
| 5 | F6 mixed CER | 0.0238 | 0.0238 whitespace-free; **0.0301 with spaces** | VERIFIED WITH CAVEAT |
| 6 | Reading order | 1.0 / 1.0 | line sequence restored on all fixture pages; **1.0 depends on whitespace-stripped Arabic anchors** (10/12 F2 pages under the earlier whitespace-preserving anchor) | VERIFIED WITH CAVEAT |
| 7 | Page mapping | 1.0 | cross-engine check: F1 12/12, F2 12/12, F5 8/8, F6 10/10, R1 55/55, R2 5/5 | VERIFIED |
| 8 | Chapter/lesson recall | 1.0 / 1.0 | recall 1.0 / 1.0 | VERIFIED |
| 9 | F5 lesson precision | 0.8 (disclosed) | 0.8, one spurious "Chapter 3 Reporting Results" lesson | VERIFIED (disclosed) |
| 10 | Table recall / figure recall | 1.0 / 1.0 | 1.0 / 1.0; table row lines preserved 10/10 | VERIFIED |
| 11 | Latin exact search | 100% | 11/11 queries exact page sets | VERIFIED |
| 12 | Arabic normalized search | 2/2 | 2/2 query page sets exact | VERIFIED |
| 13 | 46/55 real Arabic pages flagged | 46/55 (83.6%) | 46/55 (83.6%) | VERIFIED |
| 14 | 9 pages unflagged | `[2,3,4,5,7,11,12,13,15]` | same 9 pages | VERIFIED |
| 15 | "The 9 unflagged pages read correctly" | stated | **False for pages 2 and 4 (multi-column interleaving) and overstated for 4/5/11/12/13 (heavy word fragmentation)** | OVERSTATED |
| 16 | Remaining defects are "minor source artifacts" | stated | pages 4/5/11/12/13 have 35.7–50.7% short-token ratios vs healthy synthetic mean 16.2% / max 33.3%; all 9 contain 12–39 U+06CC | OVERSTATED |
| 17 | 36/55 pages contain control/private-use chars | 36 | 36 (pages 16–55 subset) | VERIFIED |
| 18 | 0 replacement characters after normalization | 0 | 0 | VERIFIED |
| 19 | Real English pages not flagged | 0/5 | 0/5 | VERIFIED |
| 20 | Real English WER 0.0–0.09 | 0.0–0.09 | 0.0–0.0909; word recall 0.94–1.0 | VERIFIED |
| 21 | Full backend suite | 48 passed | 48 passed | VERIFIED |
| 22 | `ruff check app` | clean | clean | VERIFIED |
| 23 | Migration on fresh DB | passes | passes; also verified upgrade from the **previous existing schema** with data survival | VERIFIED |
| 24 | No runtime shim | none | none; `blocker_shim_applied: false` | VERIFIED |
| 25 | Same fixtures and thresholds before/after | unchanged | synthetic PDF/GT mtimes predate both runs; PDF paths and page counts identical; thresholds identical | VERIFIED |
| 26 | "Logical-order run is never reversed" | claimed | false when `visual=True` is forced on base-form logical text (`سلام` → `مالس`); false for a mixed chunk with a visual majority | NOT REPRODUCED |
| 27 | "Brackets mirrored when a run is flipped" | claimed | false for Latin-only chunks and for formulas; observed `(Exposure)` → `Exposure) (` in the real book | NOT REPRODUCED |
| 28 | "Device space is bottom-up for every producer once tm×cm" | claimed | false for negative-y-scale transforms; extraction order reverses | NOT REPRODUCED |
| 29 | Quality measures "residual presentation forms" | claimed | structurally ineffective: `extraction_quality` is called after NFKC, so presentation forms have already been converted | NOT EFFECTIVE |
| 30 | Flagged pages "require OCR or manual review" | stated | true as a need, but the pipeline does not route flagged pages to OCR (only <40-char pages are OCR'd) | GAP |

---

## 3. Metric implementation audit

### 3.1 WER/CER arithmetic

An independent implementation (own normalisation + own Levenshtein DP) reproduced the
reported fixture means exactly:

| Fixture | Reported | Independent |
|---|---|---|
| F1 English WER | 0.0051 | 0.0051 |
| F2 Arabic CER (whitespace-free) | 0.0014 | 0.0014 |
| F2 Arabic CER (spaces preserved) | — | 0.0038 |
| F5 English WER | 0.0 | 0.0 |
| F6 mixed CER (whitespace-free) | 0.0238 | 0.0238 |
| F6 mixed CER (spaces preserved) | — | 0.0301 |

The arithmetic is correct. The per-page residuals are also reproduced
(F1 p1 0.0278, p8 0.0339; F2 p8 0.0172 caused by the page's own `1.` / `2.` list
markers; F6 pages 0.0202–0.0281).

### 3.2 What whitespace normalisation changes

Arabic CER is computed on `ar_chars()`, which strips **all** whitespace after
normalisation (`re.sub(r"\s+", "", norm_ar(s))`). That is a deliberate and consistent
choice, but it changes meaning:

- `NADH و FADH2` and `NADH وFADH2` become identical.
- `غليسرالدهيد - 3 -فوسفات` and `غليسرالدهيد-3-فوسفات` become identical.
- Intra-word splits such as `التطبیقا ت` become identical to `التطبيقات`.
- A missing word boundary is invisible; two different words can merge into the same
  character string.

The whitespace-free CER still passes the 5% threshold with spaces preserved
(0.0038 and 0.0301), so this does not flip the synthetic PASS. But the headline
0.0014 / 0.0238 values are whitespace-insensitive and should not be read as
word-boundary accuracy.

`norm_ar` also folds alef variants and `ى`→`ي`, strips tatweel and diacritics, and
NFKC-normalises. Those are standard Arabic search normalisations, but they lower CER by
construction and are not a measure of the raw text layer.

### 3.3 Reading-order independence

The metric derives its anchors from **ground-truth lines**, then finds those anchors as
substrings in the extracted page text and checks that the first-occurrence positions are
in increasing order. It is therefore not circular with the extraction implementation in
the usual sense: the expected lines come from GT, not from extraction.

Independent line-sequence checks (normalised GT lines vs extracted lines, first-match
positions, Kendall tau) found the GT sequence restored on every fixture page.

However, two weaknesses matter:

1. **The Arabic anchor key was changed post-hoc.** `anchor_key()` for Arabic now strips
   all whitespace (`re.sub(r"\s+", "", norm_ar(line))`). Under the earlier
   whitespace-preserving key, F2 pages 6 and 9 score **0.0**, because the extraction
   has `NADH و FADH2` vs GT `NADH وFADH2` and spaces around `-3-`. Under the current key
   they score **1.0**. The F2 fixture minimum would be 0.0 and the gate would fail
   under the earlier definition. The report discloses this change in §6, but the
   headline "reading order 1.0" is not robust to the metric definition.
2. **Single-anchor pages are trivially "pass".** F5 page 8 has exactly one anchor
   (`anchors=1`, `found=1`, `page_pass=True`) and is also listed in
   `reversed_pages` because `fully_reversed` is vacuously true for one position. The
   page's actual order is correct, but the metric cannot assess order there.

The `reversed_lines` diagnostic (0.8107 WER / 0.6592 CER / 0.0 order) is a useful
sanity check and is reproduced; it shows the line order is not coincidental.

### 3.4 Page mapping

The scoring check is a text-pattern check on the same pypdf extraction used by the
pipeline: `page N` / `N صفحة` / `NN / 55` / `page N of 5`. That is not fully independent
of the extraction engine.

An independent pypdfium2 text extraction (different engine) confirms the page numbers
are physically on the correct pages:

- F1 12/12, F2 12/12 (orientation-aware marker), F5 8/8, F6 10/10, R2 5/5.
- R1 39/55 with the raw visual-order text; **55/55** once the visual-order marker
  (`55 / NN`, `ةحفص N`) is matched in the orientation it is stored in.

No page shift or duplicate was found. The 4 manually verified real-book sample pages
also match. Page mapping is therefore verified; the report's "manually verified" count
of 4 is accurate, and the remaining pages are machine-verified, not visually verified.

### 3.5 Structure, search, tables

- **Structure:** recall 1.0/1.0 for chapters and lessons on F1/F2/F5/F6. Precision is
  1.0 except **F5 lessons 0.8**, caused by the documented design decision that a
  chapter without sub-headings becomes a lesson. The report discloses this.
- **Real-book structure is not gated and is poor.** R1 chapters are detected as
  `05 01`, `CHAPTER 06`, `CHAPTER 07 · FINAL`; lessons include `06 02`,
  `300 – 2500 nm`, `6 SLIDES IN THIS CHAPTER`. R2 chapters/lessons are `CHAPTER 01`…
  `CHAPTER 05`, `1. The Toe Region`. This does not affect the gate, but it means the
  real books do not have usable outlines.
- **Search:** expected pages are recomputed from GT text (`expected_search_pages`),
  not taken from the fixture's `declared_pages`. In these fixtures the two agree
  exactly, so the check is not circular in the sense of matching declared values; it is
  self-consistent with the GT text. The Arabic variant queries (`الانشائي`,
  `الاساسية`) are matched after alef/ya folding. A one-off GT correction (`fix_gt.py`)
  replaced a query with no source occurrence; this predates the remediation and is
  documented in the Gate 5.1 README.
- **Tables:** table recall 1.0 on pages 3 and 6, figure recall 1.0 on page 5, and all
  10 table row lines are preserved in page text. This is a page-presence and row-text
  check, not a cell-level table structure check (`cell_text_found` is null because the
  fixture has no cell expectations).

---

## 4. Real Arabic book: the 9 unflagged pages

### 4.1 Why they are unflagged

`extraction_quality()` only sets `is_corrupt` for:

- replacement characters,
- control/private-use characters (non-space),
- presentation-form ratio > 0.15,
- single-letter Arabic token ratio > 0.25.

The 9 pages have **0** control/replacement characters, **0** residual presentation
forms (because NFKC already removed them), and single-letter ratios below 0.25.
Pages 11/12/13 are close (22.7%, 22.8%, 20.0%) but under the threshold. Pages 2/3/7/15
are far below it. The confidence penalty still lowers confidence to 0.861–0.95, but
`needs_review` is only set when `is_corrupt` is true, so the lowered confidence has no
effect.

### 4.2 Measured signals

| Page | Flag | Conf | Single-letter | Short-token ≤3 | U+06CC | U+06BE | Verdict |
|---:|---|---:|---:|---:|---:|---:|---|
| 2 | no | 0.950 | 4.8% | 15.9% | 21 | 5 | NOT usable: two-column TOC interleaved |
| 3 | no | 0.950 | 0.0% | 21.7% | 12 | 5 | NOT usable: `تاریخ یة` split, U+06CC/06BE |
| 4 | no | 0.943 | 15.7% | 35.7% | 39 | 9 | NOT usable: boxes interleaved, brackets wrong, letters split |
| 5 | no | 0.946 | 15.3% | 40.8% | 28 | 2 | NOT usable: `ی مّ ك ن ن ا`, `الحسا س`, `ق ابلة`, `ب غّ ض` |
| 7 | no | 0.950 | 0.0% | 12.3% | 20 | 3 | NOT usable: `تص ویر`, `اللق طات`, U+06CC |
| 11 | no | 0.863 | 22.7% | 50.7% | 17 | 1 | NOT usable: `م وّ ح د ة`, `ت ب نّ ي`, bracket split |
| 12 | no | 0.861 | 22.8% | 44.3% | 21 | 1 | NOT usable: `یُ م ث ل`, `م وّ ح د`, `دُ م ج ت` |
| 13 | no | 0.893 | 20.0% | 41.3% | 24 | 1 | NOT usable: `طّ و ر`, `ج د ا`, `ت ق ر ی ب ا` |
| 15 | no | 0.950 | 8.8% | 35.3% | 15 | 0 | Partly usable table, but U+06CC and split words |

Healthy synthetic Arabic (F2) has a mean short-token ratio of 16.2% and a maximum of
33.3%. Pages 4, 5, 11, 12, 13 exceed the healthy maximum (35.7–50.7%). Every one of the
9 pages contains U+06CC Farsi yeh (12–39 occurrences) and most contain U+06BE heh
doachashmee; neither codepoint is measured by `extraction_quality()`.

### 4.3 Visual comparison with the rendered pages

Rendered pages 2, 4, 5 and 11 were inspected against the extracted text:

- **Page 2 (TOC):** the visible page is a two-column card grid (right column 01–04,
  left column 05–07). Extraction merges same-`y` chunks across the columns:
  `مقدمة وتعریفات المفاھیم الأساسیة` and `05 01` combine the right and left boxes.
  The page does **not** read correctly as a sequence; it interleaves columns.
- **Page 4:** the bottom two cards (`CORE RELATIONSHIP`, `PRACTICAL DEFINITION`) are
  interleaved in the extracted text. Brackets are wrong:
  visible `(Photographic Sensitometry)`, `(Exposure)`, `(Density)` become
  `Photographic Sensitometry) (`, `Exposure) (`, `Density). (`. Words are split
  (`یُ ع ن ى`, `الكثاف ة`, `ا ل ت عّ ر ض`).
- **Page 5:** bullet order is preserved, but words are fragmented
  (`ی مّ ك ن ن ا`, `الحسا س`, `ق ابلة`, `ب غّ ض`, `الأ ساس`).
- **Page 11:** visible `(Deutsches Institut für Normung)` is extracted as
  `Deutsches Institut für ( … Normung` across lines; `م وّ ح د ة`, `ت ب نّ ي`,
  `ا ل م و ح د` are fragmented.

The report's statement that these pages "read correctly after the visual-order repair"
is true only at the gross word-order level for some pages. It is false for the
multi-column pages, and "minor source artifacts" understates the fragmentation.

### 4.4 Sample CER on unflagged pages

`best_local_cer` reproduces the reported values, but it is an optimistic windowed
metric:

| Page | Kind | Reported/local CER | Word recall | Assessment |
|---:|---|---:|---:|---|
| 2 | heading | 0.0769 | 0.50 | only 2 of 4 words match |
| 2 | subtitle | 0.0732 | 0.625 | U+06CC + split word |
| 1 | title | 0.1364 | 0.25 | 1 of 4 words matches |
| 1 | subtitle | 0.1379 | 0.4545 | corrupted |
| 10 | heading | 0.1176 | 0.3333 | corrupted |
| 10 | subtitle | 0.0353 | 0.6429 | partially usable |
| 25 | heading | 0.0526 | 0.6667 | partially usable |
| 25 | paragraph | 0.4110 | 0.325 | heavily corrupted |

A best-local character window can find a favourable substring and understate damage.
The independent word-bag recall is the more honest signal: 0.25–0.67. The Arabic text
layer is not usable as verified text even where the local CER looks low.

---

## 5. PDF producer generality tests

Constructed with pypdf from the unmodified F2/F6 fixtures; run through
`extract_page_texts()` on an isolated path. No fixture or application file was changed.

| Case | F2 CER | F6 CER | Order | Result |
|---|---:|---:|---|---|
| Unmodified baseline | 0.0014 | 0.0238 | OK | PASS |
| `/Rotate` 90 | 0.0 | 0.0238 | OK | PASS (text layer is unaffected; rendered page rotates) |
| `/Rotate` 180 | 0.0 | 0.0238 | OK | PASS |
| `/Rotate` 270 | 0.0 | 0.0238 | OK | PASS |
| Scale 0.8 | 0.0 | 0.0238 | OK | PASS |
| Translate (120, 60) | 0.0 | 0.0238 | OK | PASS |
| Scale 0.75 + translate | 0.0 | 0.0238 | OK | PASS |
| CropBox offset/inset | 0.0 | 0.0238 | OK | PASS, but extracts text outside the visible crop |
| Declared landscape MediaBox | 0.0 | 0.0238 | OK | PASS trivially (content not re-laid-out) |
| **Physical content rotation 90** | **0.5566** | **0.7351** | **FAIL (F2)** | **FAIL** |
| **Physical content rotation 270** | **0.5706** | **0.4965** | **FAIL** | **FAIL** |
| **Negative-y scale / vertical flip** | **0.6538** | **0.6642** | **FAIL** | **FAIL** |
| **Two-column merge** | **0.7429** | **0.8238** | **FAIL (interleaved)** | **FAIL** |

### What is tested vs untested

**Tested:** Chromium logical-order PDFs (F1/F2/F5/F6), the real Quartz-style Arabic
book, the real English book, `/Rotate` 90/180/270, scale, translation, combined
scale+translate, CropBox offset, declared landscape, physical rotation, negative-y
transform, a constructed two-column page, Arabic logical order, Arabic visual order
(at the normalisation layer), mixed Arabic/Latin/digits (F6), RTL paragraphs with
Latin formulas (F6), and presentation-form Arabic.

**Not tested / not supported:** genuine multi-column producer layouts beyond the
constructed merge (the real Arabic page 2 is an observed failure), real landscape
re-layout, right-to-left column order in a producer-native two-column PDF, PDFs with
base-form visual-order Arabic and no joining-form evidence (the report itself calls
this out), PDFs whose text is inside a transformed Form XObject with a non-standard
matrix, and OCR input pages.

**Key finding:** the claim that device coordinates make line grouping producer-independent
is only true for producers whose content matrix preserves a bottom-up device space.
Physical rotation and negative-y transforms break the `-y` grouping assumption, and
same-`y` chunks in different columns are merged into one line.

**CropBox finding:** text outside the visible CropBox is still extracted. A page whose
visible area is a crop of a larger page will expose hidden text in `raw_text` and in
search. This is a potential evidence/citation risk.

### Ligature handling

The real English book exposed a concrete defect: the ligature rule suppresses a space
around a standalone ligature chunk, producing `theﬁlm` → `thefilm` and `deﬁnes` →
`defines` (the latter is correct, the former is a word merge). The heuristic cannot
distinguish an intra-word ligature from a word-initial ligature chunk. WER samples
still pass because the affected samples are not in the scored set.

---

## 6. Arabic normalisation and bidi audit

### 6.1 What works

- Presentation-form Arabic is NFKC-normalised to base letters in logical order.
- A word whose glyph forms prove visual order is reversed; a word whose forms prove
  logical order is left alone. Unit test: logical `ﺑﻢ` → `بم`; visual `ﻢﺑ` → `بم`.
- The page-level override repairs low-evidence chunks on a visual page (the real
  Arabic book's `raw_text_original` is visual order; `raw_text` is logical).
- `raw_text_original` preserves the pre-normalisation text for every page:
  F1/F5 identical to `raw_text`; F2/F6 presentation forms; R1 visual order; R2
  ligature forms. It is populated for 100% of processed pages in the isolated run.

### 6.2 What fails

**Mixed logical + visual text is not handled safely.**

- Equal evidence in one chunk: `ﻣﺤﺎﺿﺮة ﻢﻠﻗ` (logical word + visual word) scores
  `(1,1)`, so no reversal happens and the visual word stays `ملق`.
- Visual majority in one chunk: `ﻢﻠﻗ ﻢﻠﻗ ﻣﺤﺎﺿﺮة` scores `(2,1)`, so the whole chunk
  is reversed and the logical word becomes `ةرضاحم`.
- The existing test only covers a chunk that is wholly logical (`visual=True` keeps
  it); it does not cover a mixed chunk.

**The `visual=True` override can reverse genuinely logical base-form text.**
`normalize_extracted_text("سلام", visual=True)` returns `مالس`; `اختبار` returns
`رابتخا`. On a page where one producer emits visual presentation forms and another
part emits logical base-form text, the page-level decision can corrupt the logical
part. The report acknowledges the converse case (base-form visual text cannot be
detected) but not this false-positive direction.

**Visual-order Latin-only chunks are never repaired.** `normalize_extracted_text`
only reverses when `ARABIC_RE.search(result)` is true. A Latin-only chunk such as
`Photographic Sensitometry) (` is returned unchanged even with `visual=True`. This is
why the real Arabic page 4 and page 11 keep the wrong bracket order. The claim
"embedded Latin/digit runs are re-reversed and brackets mirrored" holds only inside an
Arabic-containing chunk.

**Formulas are reversed inside visual-order chunks.** `repair_visual_order("H = E × t")`
returns `t × E = H`; `_reverse_embedded_ltr` reverses single-letter tokens but not the
token sequence or operators. A visual-order RTL paragraph containing a formula will
have the formula backwards. F6's formula happens to be logical and passes; this is a
coverage gap, not a solved case.

**Punctuation can move.** `repair_visual_order("(Density).")` returns `.(Density)`.
The bracket mirroring is correct for the isolated `(ABC)` case but not for trailing
punctuation in a reversed run.

**NFKC damages scientific notation in the navigable text.**
`H₂O → H2O`, `x² → x2`, `½ → 1⁄2`, `① → 1`, `10⁻³ → 10−3`. `raw_text_original`
preserves the original, but the block/search/verification text is built from the
NFKC'd `raw_text`. For a scientific book, subscripts/superscripts/fractions can be
silently changed. The synthetic fixtures use ASCII formulas, so they do not exercise
this.

**The presentation-form quality signal is structurally ineffective.**
`process_book` calls `extraction_quality(raw_text)` where `raw_text = entry.text` has
already been NFKC-normalised. Presentation forms are gone before the quality check, so
`presentation_ratio` is 0 for every text-path page. The report's claim that the
quality check measures "residual presentation forms" is not supported by the code path.

---

## 7. Migration and regression safety

### 7.1 Migration from the previous existing schema

Isolated DB `migration_prev.db`:

1. `alembic upgrade b33515c8e35a` — previous schema, no `raw_text_original`.
2. Inserted a user, workspace, book with two pages (`raw_text` values preserved).
3. `alembic upgrade head` — added `raw_text_original` (`nullable=True`).
4. Result:
   - both pre-existing pages survive with their `raw_text`;
   - both have `raw_text_original = NULL`;
   - user, workspace, book rows survive unchanged;
   - `alembic upgrade head` again is a no-op;
   - the resulting `book_pages` schema is byte-identical to a fresh DB at head.

`raw_text_original` is never exposed by the API (`PageOut` does not include it), so the
nullable column cannot break response validation. `processing.py` populates it for new
PDF/photo pages; it is `NULL` only for pre-migration rows, which is safe.

### 7.2 Regression checks

| Check | Result |
|---|---|
| Backend test suite | **48 passed** |
| Remediation test file | **24 tests collected** |
| `ruff check app` | **All checks passed** |
| Frontend `npm run typecheck` | **exit 0** |
| Frontend `npm run build` | **exit 0** (2147 modules, 497 kB JS) |
| Frontend `npm run test` | **3 files, 9 tests passed** |

### 7.3 Unintended-change review

The repository is not under git, so this is a file-audit rather than a diff. Files
modified on the remediation date are confined to:

`backend/app/integrations/documents/{pdf,segmentation,text_processing}.py`,
`backend/app/services/processing.py`, `backend/app/models/library.py`,
`backend/app/repositories/books.py`, the new migration,
`backend/app/tests/{pdf_factory,test_extraction_remediation}.py`, and the docs.

No authentication, workspace-isolation, export, or evidence-reference module was
modified. `books.py`'s change is the Arabic search folding, and `search_blocks` still
filters on both `workspace_id` and `book_id`. No frontend source file was modified.

---

## 8. New failures discovered

1. Physical content rotation (90°/270°) breaks line grouping: F2 CER 0.5566/0.5706,
   F6 0.7351/0.4965; order checks fail.
2. Negative-y content transforms break the bottom-up device-space assumption: F2 CER
   0.6538, F6 0.6642; order reversed.
3. Multi-column pages interleave columns: constructed F2 0.7429, F6 0.8238; real
   Arabic page 2 (TOC) and page 4 (cards) show the same failure.
4. Visual-order Latin-only chunks are not repaired; brackets and names remain wrong
   (real p4, p11).
5. Mixed logical + visual text in one chunk is unrepaired when evidence is equal, and
   is over-reversed when visual evidence is the majority.
6. Visual-order formulas are reversed (`H = E × t` → `t × E = H`).
7. NFKC changes scientific notation in the navigable text.
8. The ligature no-space rule merges words (`theﬁlm` → `thefilm`).
9. CropBox is ignored during text extraction; hidden text is included.
10. `extraction_quality` does not detect U+06CC/U+06BE substitutions or multi-character
    word fragmentation, so 9 corrupt real Arabic pages are unflagged.
11. Presentation-form quality detection is dead after NFKC.
12. OCR is not routed for flagged pages with >40 characters, and not for the 9
    unflagged corrupt pages.

---

## 9. False-positive and false-negative risks

### False negatives (missed defects)

- **Real Arabic:** 9/55 corrupt pages pass as usable. The gate's ≥80% threshold permits
  up to 11 unflagged pages, and the observed 9 are all corrupt. This is the most
  important risk for the OCR phase.
- **Farsi yeh / heh doachashmee:** 374 U+06CC and 53 U+0649 occurrences across R1 are
  not measured.
- **Word fragmentation:** multi-character splits (`تص ویر`, `اللق طات`, `م وّ ح د ة`)
  do not raise the single-letter ratio.
- **Multi-column reading order:** no fixture tests it; the real book fails it.
- **Scientific notation:** NFKC silently changes it; no fixture tests it.
- **Hidden text:** CropBox-hidden text can enter search/evidence.

### False positives (healthy text rejected)

- **Single-letter threshold:** a legitimate Arabic text with a high density of the
  conjunction `و` can approach the 25% single-letter threshold; a letter-list page is
  correctly rejected, but the signal is not semantically aware.
- **Page-level visual override:** logical base-form text can be reversed on a
  majority-visual page (`سلام` → `مالس`).
- **Reading-order metric:** a page with one anchor passes trivially; F5 page 8 is
  flagged `fully_reversed` by vacuous truth even though its order is correct.
- **Search expectation:** expectations are derived from GT text rather than the
  declared pages; if GT is wrong, the metric is self-consistently wrong. In these
  fixtures declared and derived pages agree.

---

## 10. Test coverage gaps

- No end-to-end producer test for physically rotated content, negative-y transforms,
  or producer-native multi-column layouts.
- No test for visual-order Latin-only text, formulas, or trailing punctuation.
- No test for a mixed logical + visual chunk (only wholly logical or wholly visual
  chunks are tested).
- No test for NFKC damage to subscripts/superscripts/fractions.
- No test for CropBox-hidden text.
- No test for migration from the previous schema with existing rows (the report only
  tested a fresh DB; this audit adds the previous-schema test).
- No test for U+06CC/U+06BE or multi-character fragmentation detection.
- No test for OCR routing of `needs_review` pages.
- Real-book structure detection is not gated and is visibly wrong for R1/R2; no
  regression test covers it.

---

## 11. Gate 5.2 decision

| Question | Answer |
|---|---|
| Do all five declared gate checks evaluate true? | **Yes** |
| Are the synthetic metrics arithmetically reproducible? | **Yes** |
| Are fixture and threshold identities preserved? | **Yes** |
| Is the real Arabic page mapping complete? | **Yes** (55/55 cross-engine) |
| Is the real Arabic corruption honestly flagged? | **Partially:** 46/55, but 9 corrupt pages are unflagged |
| Is the gate a general extraction-quality guarantee? | **No** |
| Is the Arabic text layer usable as verified evidence? | **No** |
| Is it safe to proceed to OCR? | **Conditionally yes**, with the routing and detection fixes in §1.3 |

**Bottom line:** Gate 5.2 passes as a narrow, disclosed gate. The remediation did fix
the P0 line-order and presentation-form failures, the reported synthetic numbers are
real, the migration and regression checks are sound, and page mapping is genuinely
verified. The gate should not be read as evidence that the real Arabic book is usable,
that reading order generalises to rotated/multi-column producers, or that the quality
flag is a reliable OCR router. Proceeding to OCR is the right next step **only** if all
flagged pages and the 9 unflagged corrupt pages are routed to OCR/manual review and the
Arabic text layer is not promoted to verified evidence.

---

## 12. Reproduction

All commands used the isolated environment; no application file was edited.

```powershell
# independent WER/CER recomputation
python ...\gate52_audit\recompute.py

# independent line-order / structure / marker checks
python ...\gate52_audit\order_structure.py

# real Arabic unflagged-page investigation
python ...\gate52_audit\real_arabic.py

# producer variants (rotated, cropped, scaled, flipped, two-column)
python ...\gate52_audit\producer_test.py

# bidi / NFKC / quality unit tests
python ...\gate52_audit\bidi_test.py

# migration from the previous schema
python ...\gate52_audit\migration_test.py

# regression checks
cd backend; .venv\Scripts\python.exe -m pytest -q
cd backend; .venv\Scripts\python.exe -m ruff check app
cd frontend; npm run typecheck; npm run build; npm run test
```

Machine-readable findings: [`docs/GATE_5_2_INDEPENDENT_AUDIT.json`](GATE_5_2_INDEPENDENT_AUDIT.json).
