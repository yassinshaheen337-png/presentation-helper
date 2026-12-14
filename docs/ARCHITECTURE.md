# Architecture

## 1. Topology (local-first, cloud-migratable)

```
Browser (React SPA)
   │  same-origin session cookie
   ▼
FastAPI app  ──────────────►  SQLite (SQLAlchemy 2.0 + Alembic)
   │  reads/writes               │
   ▼                             │ jobs table (single source of truth)
Local storage adapter           │
 storage/originals              ▼
 storage/page_images      Worker process (python -m app.workers.worker)
 storage/assets                 │
 storage/exports                ├── documents: pypdf text, pypdfium2 render
   │                            ├── ocr: Tesseract CLI (optional)
   └── /api/v1/... (auth)       ├── ai: provider registry (ollama / openai-compatible)
                                └── presentations: python-pptx
```

No microservices. No Redis, no Celery, no message broker. The database `jobs` table is the
queue so the worker can be moved to another machine later by pointing it at the same
database.

## 2. Backend layout

```
backend/app/
  api/v1/            routes grouped by feature (auth, books, reader, presentations,
                     verification, editor, admin, settings)
  core/              settings, security (hashing, sessions), errors, i18n strings
  database/          engine, session dependency, base
  models/            SQLAlchemy models, one module per aggregate
  schemas/           Pydantic request/response models (strict)
  repositories/      all SQL lives here; every query takes workspace_id
  services/          business logic (books, processing, generation, verification, export)
  integrations/
    ai/              provider interface + deterministic local provider + adapters
    ocr/             OCR provider interface + tesseract + null provider
    documents/       pdf text extraction, page rendering, block heuristics
    presentations/   slide model → PPTX renderer, themes, RTL handling
  workers/           job loop entry point + task handlers
  security/          path guards, upload validation, audit log helpers
```

## 3. Data isolation

- `workspace_id` is on every content table; repositories require it as an argument and
  every query filters on it.
- Route dependencies resolve `current_user` → `current_workspace`; object lookups use
  `get_or_404(workspace_id, id)` so foreign IDs produce 404 (no existence oracle).
- File paths are never taken from user input. They are `storage/<bucket>/<uuid4>.<ext>`
  and resolved through a guard that rejects traversal above the storage root.
- Admin access to private content is denied by default. Admin sees counts, job errors and
  storage metrics only; an explicit, audited "support access" action is required to read
  a book, and it is written to `audit_logs`.

## 4. Processing pipeline

Job states: `queued → processing → completed | failed | needs_review`.

Stages per job: validate → store original → detect pages → render page images (WebP/PNG,
configurable DPI) → extract text per page (pypdf) → if a page yields too little text,
mark `ocr_required` → OCR if available → block segmentation (headings, paragraphs,
tables, figures) → chapter/lesson tree → persist blocks with page id, page number,
language, confidence, bbox, pipeline version → job result.

Every stage records `stage`, `progress`, `detail` in `jobs`. Failures store a machine
code plus a human message; retry increments `attempts` and preserves history.

Uncertain pages are flagged and surfaced in the reader and in the workspace dashboard.

## 5. Presentation model

`PresentationConfig → StructuredDeck (validated JSON) → Slide rows → PPTX`.

`StructuredDeck` is the single intermediate format used by generation, the editor, the
verification engine and the exporter. Slides hold layout id, title, ordered elements
(text/table/image/bullets), source refs, claim ids, speaker notes, and language.

Themes are pure data (colors, fonts, spacing) so they can be swapped without touching
rendering code.

## 6. Verification

Claims are stored per slide (`slide_claims`) with their origin (`source_extract`,
`ai_rewrite`, `manual_edit`, `external`) and evidence block ids.

The engine:
1. loads claim + evidence blocks (workspace-scoped, same book);
2. checks page openness;
3. normalizes Arabic (diacritics, tatweel, alef/ya/ta-marbuta) and English;
4. computes coverage and numeric/proper-noun consistency;
5. assigns status and explanation, writes a `verification_reports` row (append-only).

Export requires every claim in a non-blocking state or an explicit, recorded human
resolution per claim (`resolution` + `resolved_by` + `resolved_at`).

## 7. AI provider abstraction

```
class AIProvider(Protocol):
    name: str
    available: bool
    async def complete(self, prompt: str, *, system: str | None = None,
                       json_schema: dict | None = None) -> str
```

Implementations: `NoopProvider` (default; raises `AIUnavailable` with a clear message),
`OllamaProvider` (localhost REST), `OpenAICompatibleProvider` (base URL + key from env).
Selected via `AI_PROVIDER` env var. The app starts and works with `AI_PROVIDER=none`.

Anything the AI returns is untrusted text: it is validated against the slide schema, then
routed through verification. AI never sets a verification status itself.

## 8. Frontend

- Vite + React 19 + TypeScript (strict) + React Router + TanStack Query + Zustand for
  UI-only state (theme, locale, editor selection).
- Tailwind v4 with CSS variables for semantic tokens; light/dark via `.dark` class.
- `dir` is set on `<html>` from locale; logical CSS properties (`ms-`, `me-`, `text-start`)
  everywhere so RTL is real, not mirrored with hacks.
- `features/*` folders mirror the backend features. All server access goes through
  `services/api.ts` — no ad-hoc fetch calls in components.
- Reader renders server-generated page images (pypdfium2) plus the extracted block list,
  so the reader works without shipping a PDF.js worker and keeps the original file
  private behind auth.

## 9. Migration path to cloud

| Local | Cloud |
|-------|-------|
| SQLite | PostgreSQL (SQLAlchemy dialect only) |
| `storage/` adapter | R2/S3 adapter behind the same `StorageBackend` protocol |
| Worker process | Container/queue consumer reusing the same task handlers |
| Session cookie | Same cookie model works behind HTTPS; optional Google OAuth already implemented |

None of these are required for local development.
