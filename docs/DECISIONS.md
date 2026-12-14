# Architecture Decision Records

## ADR-001 — Project-local Python 3.13 instead of the installed 3.14
Date: 2026-11-09
Context: System Python is 3.14.7. Several scientific/PDF wheels still lag on 3.14 and
compilation on Windows is fragile. Global installs must not be touched.
Decision: `uv` manages a project-local venv from the already-present CPython 3.13.15.
No global Python is modified. Documented in `docs/DEPENDENCIES.md`.

## ADR-002 — No PyMuPDF (AGPL)
PyMuPDF would be the most convenient PDF library but is AGPL-3.0, which is unacceptable
for a future proprietary SaaS. Use `pypdf` (text, BSD) and `pypdfium2` (rendering,
Apache-2.0 + BSD-3 PDFium).

## ADR-003 — DB-backed job queue instead of Celery/Redis
Single machine, single user per workspace in the MVP. A `jobs` table polled by a separate
worker process gives real background processing, retries, status and error reporting with
zero extra infrastructure. The handler functions are transport-agnostic so they can be
moved to a real queue in the cloud.

## ADR-004 — Server-rendered page images instead of client-side PDF.js
Rendering with pypdfium2 and serving authenticated page images keeps the original PDF
private (no public URL, no unauthenticated blob), works identically on all browsers, and
avoids shipping a JS worker. Zoom = re-render at a different DPI, so zoom stays crisp.
Text layer comes from stored `content_blocks`, which is also the data the reader and the
generator need anyway.

## ADR-005 — Deterministic generation as the default, AI as an opt-in layer
The product must work with zero API cost. The default "generator" is a deterministic
extractive composer: it builds slides from real content blocks, so every claim is
source-supported by construction. AI providers can paraphrase/expand, but their output is
marked `ai_rewrite` and must pass verification like anything else. We never pretend the
deterministic path is a language model.

## ADR-006 — Verification is rule-based first
Claim verification compares claim text against stored evidence (normalized token overlap,
numeric/entity checks, page-openability) and records method `rule_check_v1`. Model
agreement is never used as proof. This yields reproducible, auditable results offline.

## ADR-007 — Stdlib scrypt for password hashing, DB session tokens
`hashlib.scrypt` is in the standard library and is memory-hard; no extra dependency and
no bcrypt wheel issues on Windows. Sessions are random 256-bit tokens stored hashed in the
`sessions` table and sent as `HttpOnly`, `SameSite=Lax`, `Secure`-when-HTTPS cookies.

## ADR-008 — Uploaded documents are untrusted
Uploads are validated by magic bytes, size, and successful PDF open, never by extension or
browser MIME. Extracted text is data, never instructions. Nothing in a book can change
application behavior; prompt-injection strings are stored as text and passed to AI
providers only inside a clearly delimited untrusted block.

## ADR-009 — Localization without an i18n framework
A typed dictionary (`locales/{ar,en}`) with a `t()` helper and a Zustand locale store
covers two languages with no runtime dependency, and keeps Arabic-first layout decisions
explicit (`dir`, logical properties).
