# Academic AI Workspace

A local-first, multi-workspace workspace for university professors to turn their own books
and lecture notes into **source-traceable** presentation decks.

Every factual claim in a generated deck is linked to a real content block and page from the
uploaded book, checked by a deterministic rule engine, and blocked from export until any
unverified or conflicting claim is explicitly resolved by a human. The app works fully
offline with no paid services; AI features are optional and always marked as such.

## Integrity rules (enforced in code)

- A claim is `verified` only when stored evidence exists, belongs to the same book, and its
  page can actually be opened.
- Generated bullets are extractive by default: they are sentences taken from extracted
  source text, not invented text.
- Numbers in a claim that do not appear on the linked source page become `conflicting` and
  block export.
- Verification reports are append-only. Every edit re-runs verification.
- Export is blocked on `unsupported`, `conflicting`, or `needs_human_review` claims until a
  professor records a resolution (who/when/reason).
- Titles, section labels, and professor-provided learning objectives are marked
  `claim_exempt` and never become claims.
- Scanned pages without OCR are stored, rendered, and flagged for review — never guessed.

## Stack

- **Backend**: Python 3.13, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, SQLite (local),
  stdlib `hashlib.scrypt` password hashing, DB-backed job queue + separate worker.
- **Documents**: `pypdf` (text extraction, BSD) and `pypdfium2` (page rendering,
  Apache-2.0/BSD-3). No AGPL libraries.
- **Exports**: `python-pptx`.
- **OCR**: Tesseract CLI when installed; otherwise pages are flagged `needs_review`.
- **Frontend**: React 19, TypeScript (strict), Vite, Tailwind CSS v4, TanStack Query,
  Zustand, React Router, lucide icons.
- **Languages**: Arabic (RTL) and English (LTR), equal layout support; light/dark themes.

## Project layout

```
backend/app/{api,core,database,models,schemas,repositories,services,integrations,workers,security}
frontend/src/{app,components,features,hooks,lib,services,stores,types,locales}
storage/{originals,page_images,assets,exports}   # private; never served statically
docs/
```

## Quick start (Windows PowerShell)

Prerequisites: Python 3.13 available through `uv`, Node.js 20+.

```powershell
# 1. Configuration
Copy-Item .env.example .env
#    Edit .env if you want OCR, AI, or Google sign-in. The defaults work offline.

# 2. Backend
cd backend
uv venv --python 3.13 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 3. Worker (second terminal)
cd backend
.venv\Scripts\python.exe -m app.workers.worker

# 4. Frontend (third terminal)
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>, register the first professor account, upload a PDF, wait for
processing, then generate a presentation from detected lessons.

The Vite dev server proxies `/api` to `http://127.0.0.1:8000`, so cookies are same-origin.

### Single-process production-style run

```powershell
cd frontend; npm run build
cd ..\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

When `frontend/dist` exists, FastAPI serves the built SPA at `/` and the API under
`/api/v1`. Keep the worker running as a separate process.

## Optional integrations

| Feature | Configuration | Behavior when absent |
| --- | --- | --- |
| OCR | `OCR_PROVIDER=tesseract`, `TESSERACT_CMD`, `TESSERACT_LANGUAGES` | Scanned pages are flagged `needs_review` with reason "OCR unavailable". |
| AI chat edits | `AI_PROVIDER=ollama` or `openai_compatible`, `AI_BASE_URL`, `AI_MODEL` | Preview returns `available: false` with a message; the app stays usable. |
| Google sign-in | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, redirect URI | Google button is hidden/disabled; email + password works. |

AI can only *rewrite* existing extracted sentences. Rewritten text is stored as
`ai_rewrite` and verified like any other claim; it is never treated as new evidence.

## Verification workflow

1. Upload a PDF or page photographs.
2. The worker renders pages, extracts text, segments blocks, and detects chapters/lessons.
3. Select lessons and generate a deck (deterministic, extractive).
4. Open **Verify**: inspect each claim, its source snippet, and page numbers.
5. Resolve any blocking claim with `accepted_as_external`, `accepted_with_edit`, or
   `dismissed`, and optionally edit the text to match the source.
6. Export PPTX (and a source-pages PDF) once no unresolved blocking claims remain.

## Storage and security

- Originals, page images, assets, and exports live under a private `storage/` root and are
  only reachable through authenticated API routes. They are never served statically.
- Sessions are random tokens stored hashed in the database; the cookie is HttpOnly,
  SameSite=Lax, and `Secure` when `SECURE_COOKIES=true`.
- Unsafe requests with an untrusted `Origin`/`Referer` are rejected (CSRF defense).
- Library and presentation repository queries are scoped by `workspace_id` (directly or
  through a verified owning book); cross-workspace access returns 404.
- No stack traces, SQL, or filesystem paths are returned to clients.

## Commands

```powershell
# Backend
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
.venv\Scripts\python.exe -m app.workers.worker
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check

# Frontend
cd frontend
npm run dev
npm run typecheck
npm run test
npm run build
npm run lint
```

## Verified status

Validated on 2026-11-09 in an isolated database and storage root:

- Backend: `pytest -q` — 24 passed; `ruff check` — clean.
- Frontend: `npm run typecheck` — clean; `npm run test` — 9 passed; `npm run build` —
  succeeds; `npm run lint` — no errors (effect-sync warnings only).
- End-to-end through the Vite proxy against a real generated PDF — 32 checks passed:
  registration/session, upload + processing, page text and authenticated PNG rendering,
  in-book search, outline recovery, deck generation, claim verification, PPTX and
  source-PDF export, numeric tampering → `conflicting` → export 409 → human resolution →
  export 200, version history/restore, AI-unavailable behavior, and cross-workspace denial.

See `docs/PROGRESS.md` for the detailed log.

## Known limitations

- OCR needs a locally installed Tesseract with the desired language data. Without it,
  scanned pages cannot be verified and remain `needs_review`.
- Table extraction is heuristic (text gaps), not a layout model.
- AI chat editing requires a local/self-hosted provider; nothing is sent anywhere by default.
- Figure handling uses rendered page regions; there is no vector figure extraction.
- SQLite and local filesystem storage are the defaults. The storage and repository layers
  are separated so PostgreSQL and object storage can be adopted later.
- Google OAuth has not been exercised against a live Google account in this environment.

## Documentation

- `docs/PRD.md` — product requirements and scope
- `docs/ARCHITECTURE.md` — components, data model, flows
- `docs/DECISIONS.md` — accepted architecture decisions (ADRs)
- `docs/DEPENDENCIES.md` — dependency and license register
- `docs/ROADMAP.md` — phased checklist and known limitations
- `docs/PROGRESS.md` — build and validation log

## License notes

All runtime dependencies are permissive (MIT/BSD/Apache-2.0). `PyMuPDF` (AGPL) is
deliberately excluded. Review `docs/DEPENDENCIES.md` before redistribution.
