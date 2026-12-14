# Dependency Register

Rule: permissive licenses only (MIT / Apache-2.0 / BSD / ISC). No AGPL, GPL, SSPL,
non-commercial or "source-available" dependencies unless the product owner approves.

Verified: 2026-11-09.

## Backend (Python 3.13.15, project-local venv via uv)

| Package | Version | License | Use | Notes |
|---|---|---|---|---|
| fastapi | 0.162.2 | MIT | HTTP API | |
| starlette | 1.x | BSD-3-Clause | ASGI toolkit | transitive |
| uvicorn | 0.54.0 | BSD-3-Clause | ASGI server | |
| sqlalchemy | 2.1.8 | MIT | ORM / Core | |
| alembic | 1.20.1 | MIT | migrations | |
| pydantic | 2.14.3 | MIT | validation | |
| pydantic-settings | 2.16.2 | MIT | env config | |
| python-multipart | 0.0.33 | Apache-2.0 | uploads | |
| email-validator | 2.3.0 | Unlicense (public domain) | email validation | |
| pypdf | 7.0.0 | BSD-3-Clause | PDF text extraction | |
| pypdfium2 | 5.15.1 | Apache-2.0 / BSD-3-Clause (bundled PDFium) | page rendering | PDFium is BSD-3 |
| pillow | 13.0.0 | MIT-CMU (HPND) | image handling, photo ingest | permissive |
| httpx | 0.28.1 | BSD-3-Clause | Google OIDC calls, tests | |
| python-pptx | 1.0.2 | MIT | PPTX export | |
| pytest / pytest-asyncio | 9.2.0 / 1.4.1 | MIT | tests | dev only |
| ruff | 0.17.4 | MIT | lint/format | dev only |

Concrete install pins live in `backend/requirements.txt` and
`backend/requirements-dev.txt`. `backend/pyproject.toml` declares compatible ranges for
packaging.

### Rejected (license incompatible with a proprietary SaaS)

| Package | License | Why rejected |
|---|---|---|
| PyMuPDF (fitz) | **AGPL-3.0** (or paid commercial) | AGPL is incompatible with a closed SaaS. Replaced by pypdf + pypdfium2 (BSD/Apache). |
| Docling (+ torch) | MIT (Docling), BSD (torch) | Not rejected for license but for weight: pulls ~2.5 GB of models/deps, no confirmed benefit within 6 GB VRAM, and unnecessary for the MVP pipeline. |
| pdfplumber | MIT | Deferred: pdfminer.six adds weight; pypdf text + layout heuristics cover the MVP. Revisit for table extraction. |
| Celery / Redis | BSD | Deferred: extra infrastructure with no benefit at single-user scale; DB-backed job table is enough and is cloud-migratable. |

### Optional external tools (not bundled)

| Tool | License | Status |
|---|---|---|
| Tesseract OCR | Apache-2.0 | Not installed on this machine. OCR adapter detects it; without it pages are flagged `needs_review`, never faked. User installs via `winget install UB-Mannheim.TesseractOCR` if wanted. |
| PaddleOCR / RapidOCR | Apache-2.0 | Not installed. Models ~10-20 MB; requires owner approval before download. |
| Ollama | MIT | Optional AI provider, localhost only. Models not downloaded without approval. |

## Frontend (Node 24.22.0)

| Package | License | Use |
|---|---|---|
| react / react-dom | MIT | UI |
| react-router-dom | MIT | routing |
| @tanstack/react-query | MIT | server state |
| zustand | MIT | UI state |
| lucide-react | ISC | icons |
| clsx | MIT | class helper |
| tailwind-merge | MIT | class helper |
| class-variance-authority | Apache-2.0 | component variants |
| tailwindcss + @tailwindcss/vite | MIT | styling |
| vite / @vitejs/plugin-react | MIT | build |
| typescript | Apache-2.0 | types |
| vitest | MIT | unit tests |
| @testing-library/* | MIT | component tests |
| jsdom | MIT | test DOM |

Deferred: `framer-motion` (MIT) — not installed; CSS transitions cover the restrained
animations required. `react-pdf`/`pdfjs-dist` (Apache-2.0) — not installed; pages are
rendered server-side so the original file stays behind auth. `tiptap` (MIT) — deferred
until rich-text editing beyond structured slide text is needed.

## Fonts

No paid fonts. Export uses fonts installed on the system or bundled-free families:
DejaVu Sans / Noto Sans Arabic / Noto Naskh Arabic (OFL-1.1) when present. Missing fonts
fall back to Arial / Times New Roman, and the exporter records which font was used.

## Services

No paid services. No paid APIs. No credit card required. Google OAuth is optional and
free. Hosting for local development is `localhost` only.
