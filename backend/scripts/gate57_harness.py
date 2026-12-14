"""Gate 5.7 real-book revalidation harness.

Runs the two original books through the current pipeline using an isolated
SQLite database and storage root. The source PDFs are copied (never modified)
and hashed before and after the run. The harness writes a raw JSON snapshot
that a separate analysis step turns into the gate deliverables.

Usage (from backend/):
    .venv\\Scripts\\python.exe scripts\\gate57_harness.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import tracemalloc
from datetime import UTC, datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
TMP = Path(r"C:\Users\BAHR-STOR\AppData\Local\Temp\opencode\gate57")
INPUTS = TMP / "inputs"
DB_PATH = TMP / "gate57.db"
STORAGE = TMP / "storage"
RAW_PATH = TMP / "gate57_raw.json"

SOURCES = {
    "arabic": Path(r"C:\Users\BAHR-STOR\Documents\AAI\photographic_sensitometry [Autosaved].pdf"),
    "english": Path(r"C:\Users\BAHR-STOR\Documents\temp\Photographic Sensitometry - Educational Book.pdf"),
}

TMP.mkdir(parents=True, exist_ok=True)
INPUTS.mkdir(parents=True, exist_ok=True)
STORAGE.mkdir(parents=True, exist_ok=True)

os.environ["DATABASE_URL"] = f"sqlite:///{DB_PATH.as_posix()}"
os.environ["STORAGE_ROOT"] = str(STORAGE)
os.environ["AI_PROVIDER"] = "none"
os.environ["OCR_PROVIDER"] = "tesseract"
os.environ["TESSERACT_CMD"] = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
os.environ["TESSERACT_TESSDATA"] = r"C:\Users\BAHR-STOR\AppData\Local\Tesseract-OCR\tessdata"
os.environ["TESSERACT_LANGUAGES"] = "ara+eng"
os.environ["ALLOW_REGISTRATION"] = "true"
os.environ["ENVIRONMENT"] = "test"
os.environ["PAGE_RENDER_DPI"] = "140"
os.environ["OCR_RENDER_DPI"] = "300"

sys.path.insert(0, str(BACKEND))

import hashlib  # noqa: E402

from pypdf import PdfReader  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def migrate() -> dict:
    if DB_PATH.exists():
        DB_PATH.unlink()
    env = os.environ.copy()
    started = time.perf_counter()
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    return {
        "command": f"{sys.executable} -m alembic upgrade head",
        "returncode": completed.returncode,
        "seconds": round(time.perf_counter() - started, 3),
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
        "db_path": str(DB_PATH),
        "db_bytes": DB_PATH.stat().st_size if DB_PATH.exists() else 0,
    }


def main() -> int:
    report: dict = {
        "gate": "5.6",
        "started_at": datetime.now(UTC).isoformat(),
        "sources": {},
        "migration": {},
        "environment": {},
        "books": {},
        "evidence": {},
        "correction_test": {},
        "isolation": {},
        "hashes_after": {},
    }

    for key, source in SOURCES.items():
        if not source.exists():
            report["sources"][key] = {"path": str(source), "available": False}
            continue
        digest_before = sha256(source)
        copy = INPUTS / f"{key}.pdf"
        shutil.copy2(source, copy)
        report["sources"][key] = {
            "path": str(source),
            "available": True,
            "bytes": source.stat().st_size,
            "modified": source.stat().st_mtime,
            "sha256_before": digest_before,
            "copy_path": str(copy),
            "copy_sha256": sha256(copy),
            "page_count_pypdf": len(PdfReader(str(copy), strict=False).pages),
        }

    if not all(item.get("available") for item in report["sources"].values()):
        report["finished_at"] = datetime.now(UTC).isoformat()
        RAW_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("blocked: a source PDF is missing")
        return 2

    report["migration"] = migrate()
    if report["migration"]["returncode"] != 0:
        report["finished_at"] = datetime.now(UTC).isoformat()
        RAW_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("blocked: migration failed")
        return 3

    # Imports happen only after DATABASE_URL / STORAGE_ROOT are set.
    from fastapi.testclient import TestClient  # noqa: E402
    from sqlalchemy import select  # noqa: E402

    from app.core.config import get_settings  # noqa: E402
    from app.database.session import SessionLocal  # noqa: E402
    from app.integrations.ocr.provider import get_ocr_provider  # noqa: E402
    from app.main import app  # noqa: E402
    from app.models import (  # noqa: E402
        AuditLog,
        Book,
        BookPage,
        ContentBlock,
        Job,
        PageLayout,
    )
    from app.workers.worker import run_job  # noqa: E402

    settings = get_settings()
    provider = get_ocr_provider()
    report["environment"] = {
        "os": os.name,
        "python": sys.version,
        "python_executable": sys.executable,
        "database_url": settings.database_url,
        "storage_root": str(settings.storage_root),
        "page_render_dpi": settings.page_render_dpi,
        "ocr_render_dpi": settings.ocr_render_dpi,
        "ocr_provider": settings.ocr_provider,
        "tesseract_cmd": settings.tesseract_cmd,
        "tesseract_languages": settings.tesseract_languages,
        "tesseract_provider_available": provider.available,
        "tesseract_provider_class": type(provider).__name__,
        "tesseract_effective_languages": (
            provider._effective_languages() if provider.available else ""  # noqa: SLF001
        ),
        "ai_provider": settings.ai_provider,
        "pipeline_version": "pipeline-1.2",
        "source_hashes_recorded": True,
    }

    books: dict[str, str] = {}
    with TestClient(app) as client:
        register = client.post(
            "/api/v1/auth/register",
            json={
                "email": "gate57-prof@example.edu",
                "password": "correct-horse-battery",
                "display_name": "Gate 5.7 Reviewer",
                "locale": "en",
            },
        )
        report["register_status"] = register.status_code
        if register.status_code != 201:
            report["register_body"] = register.text[:500]

        for key, source in SOURCES.items():
            data = (INPUTS / f"{key}.pdf").read_bytes()
            response = client.post(
                "/api/v1/books",
                files={"file": (source.name, data, "application/pdf")},
                data={
                    "title": f"Gate 5.7 {key.title()} Photographic Sensitometry",
                    "author": "",
                    "subject": "Photographic Sensitometry",
                    "language": "ar" if key == "arabic" else "en",
                },
            )
            if response.status_code != 201:
                report["books"][key] = {"upload_status": response.status_code, "body": response.text[:800]}
                continue
            payload = response.json()
            book_id = payload["book"]["id"]
            books[key] = book_id

            tracemalloc.start()
            process_started = time.perf_counter()
            with SessionLocal() as db:
                job = db.get(Job, payload["job_id"])
                run_job(job.id)
            process_seconds = time.perf_counter() - process_started
            _current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            detail = client.get(f"/api/v1/books/{book_id}")
            outline = client.get(f"/api/v1/books/{book_id}/outline")
            book_data = detail.json() if detail.status_code == 200 else {}
            report["books"][key] = {
                "upload_status": response.status_code,
                "book_id": book_id,
                "job_id": payload["job_id"],
                "process_seconds": round(process_seconds, 3),
                "process_peak_traced_mb": round(peak / (1024 * 1024), 3),
                "detail_status": detail.status_code,
                "outline_status": outline.status_code,
                "book": book_data,
                "outline": outline.json() if outline.status_code == 200 else {},
            }

        # Per-page snapshots from the API and the database.
        from app.models import ContentBlock as BlockModel

        for key, book_id in books.items():
            detail = client.get(f"/api/v1/books/{book_id}")
            if detail.status_code != 200:
                continue
            book_data = detail.json()
            pages = []
            with SessionLocal() as db:
                book = db.get(Book, book_id)
                db_pages = db.execute(
                    select(BookPage).where(BookPage.book_id == book_id).order_by(BookPage.page_number)
                ).scalars().all()
                layouts = db.execute(
                    select(PageLayout).where(PageLayout.book_id == book_id)
                ).scalars().all()
                layouts_by_page: dict[tuple[int, str], PageLayout] = {
                    (row.page_number, row.source): row for row in layouts
                }
                blocks = db.execute(
                    select(BlockModel).where(BlockModel.book_id == book_id)
                ).scalars().all()
                blocks_by_page: dict[int, list[ContentBlock]] = {}
                for block in blocks:
                    blocks_by_page.setdefault(block.page_number, []).append(block)
                for page in db_pages:
                    page_out = client.get(f"/api/v1/books/{book_id}/pages/{page.page_number}").json()
                    layout_rows = {}
                    for source in ("text", "ocr"):
                        row = layouts_by_page.get((page.page_number, source))
                        if row is None:
                            continue
                        layout_rows[source] = {
                            "engine": row.engine,
                            "layout_version": row.layout_version,
                            "direction": row.direction,
                            "block_count": row.block_count,
                            "page_width": row.page_width,
                            "page_height": row.page_height,
                            "layout": json.loads(row.layout_json),
                        }
                    page_blocks = sorted(
                        blocks_by_page.get(page.page_number, []), key=lambda item: item.order_index
                    )
                    pages.append(
                        {
                            "page_number": page.page_number,
                            "width": page.width,
                            "height": page.height,
                            "image_path": page.image_path,
                            "language": page.language,
                            "extraction_method": page.extraction_method,
                            "confidence": page.confidence,
                            "needs_review": page.needs_review,
                            "review_reason": page.review_reason,
                            "char_count": page.char_count,
                            "ocr_confidence": page.ocr_confidence,
                            "ocr_candidate": page.ocr_candidate,
                            "ocr_candidate_reason": page.ocr_candidate_reason,
                            "ocr_state": page.ocr_state,
                            "ocr_text": page.ocr_text or "",
                            "raw_text": page.raw_text,
                            "raw_text_original": page.raw_text_original or "",
                            "corrected_by": page.corrected_by,
                            "corrected_at": page.corrected_at.isoformat() if page.corrected_at else None,
                            "api": page_out,
                            "layouts": layout_rows,
                            "blocks": [
                                {
                                    "block_type": block.block_type,
                                    "text": block.text,
                                    "bbox": block.bbox,
                                    "order_index": block.order_index,
                                    "confidence": block.confidence,
                                    "needs_review": block.needs_review,
                                    "language": block.language,
                                    "data": json.loads(block.data or "{}"),
                                }
                                for block in page_blocks
                            ],
                        }
                    )
                audit = db.execute(
                    select(AuditLog).where(AuditLog.workspace_id == book.workspace_id)
                ).scalars().all()
                report["books"][key]["audit_actions_initial"] = sorted({row.action for row in audit})
                report["books"][key]["pages"] = pages

        # Correction + review flow on a disposable page, plus layout survival.
        arabic_id = books.get("arabic")
        arabic_first_review_page = None
        if arabic_id:
            with SessionLocal() as db:
                page = db.execute(
                    select(BookPage)
                    .where(BookPage.book_id == arabic_id)
                    .order_by(BookPage.page_number)
                ).scalars().first()
                if page is not None:
                    arabic_first_review_page = page.page_number
            if arabic_first_review_page:
                before = client.get(f"/api/v1/books/{arabic_id}/pages/{arabic_first_review_page}").json()
                corrected = client.patch(
                    f"/api/v1/books/{arabic_id}/pages/{arabic_first_review_page}",
                    json={
                        "text": (before.get("raw_text") or "") + "\n[Gate 5.7 reviewer correction]",
                        "resolve_review": True,
                        "review_note": "Gate 5.7 manual review",
                    },
                )
                after = client.get(f"/api/v1/books/{arabic_id}/pages/{arabic_first_review_page}").json()
                with SessionLocal() as db:
                    audit = db.execute(
                        select(AuditLog)
                        .where(AuditLog.action.in_(["page.manual_text", "page.resolve_review"]))
                        .order_by(AuditLog.created_at)
                    ).scalars().all()
                    layouts_after = db.execute(
                        select(PageLayout).where(PageLayout.book_id == arabic_id)
                    ).scalars().all()
                    book = db.get(Book, arabic_id)
                report["correction_test"] = {
                    "book_id": arabic_id,
                    "page_number": arabic_first_review_page,
                    "patch_status": corrected.status_code,
                    "corrected_by": after.get("corrected_by"),
                    "corrected_at": after.get("corrected_at"),
                    "needs_review_after": after.get("needs_review"),
                    "text_contains_marker": "[Gate 5.7 reviewer correction]" in (after.get("raw_text") or ""),
                    "raw_text_original_changed": (
                        before.get("raw_text_original") != after.get("raw_text_original")
                    ),
                    "layout_rows_after_correction": len(layouts_after),
                    "audit": [
                        {
                            "action": row.action,
                            "user_id": row.user_id,
                            "created_at": row.created_at.isoformat(),
                            "meta": json.loads(row.meta or "{}"),
                        }
                        for row in audit
                    ],
                    "book_status": book.status if book else None,
                }

        # Workspace isolation: a second account must not see the first book.
        from app.tests.conftest import register as register_helper

        intruder = register_helper(client, "gate57-intruder@example.edu", name="Gate 5.7 Intruder")
        isolation = {"intruder_workspace": intruder.get("workspace_id"), "checks": {}}
        if arabic_id:
            isolation["checks"]["book_detail"] = client.get(f"/api/v1/books/{arabic_id}").status_code
            isolation["checks"]["page_detail"] = client.get(
                f"/api/v1/books/{arabic_id}/pages/1"
            ).status_code
            isolation["checks"]["book_list_total"] = client.get("/api/v1/books").json().get("total")
            isolation["checks"]["delete"] = client.delete(f"/api/v1/books/{arabic_id}").status_code
        report["isolation"] = isolation

    for key, source in SOURCES.items():
        report["hashes_after"][key] = {
            "path": str(source),
            "sha256": sha256(source) if source.exists() else None,
            "unchanged": (
                source.exists()
                and report["sources"][key].get("sha256_before") == sha256(source)
            ),
        }

    report["finished_at"] = datetime.now(UTC).isoformat()
    RAW_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {RAW_PATH}")
    for key, info in report["books"].items():
        book = info.get("book") or {}
        print(
            key,
            "status=", book.get("status"),
            "pages=", book.get("page_count"),
            "seconds=", info.get("process_seconds"),
            "peakMB=", info.get("process_peak_traced_mb"),
        )
    print("correction test:", report["correction_test"].get("patch_status"), report["correction_test"].get("needs_review_after"))
    print("isolation:", report["isolation"].get("checks"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

