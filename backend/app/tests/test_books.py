from __future__ import annotations

from app.tests.conftest import register
from app.tests.pdf_factory import TEXT_BOOK_PAGES, make_pdf


def _upload_book(client, pages=TEXT_BOOK_PAGES, title="Cell Biology"):
    response = client.post(
        "/api/v1/books",
        files={"file": ("cell-biology.pdf", make_pdf(pages), "application/pdf")},
        data={"title": title, "author": "Dr. Test", "subject": "Biology", "language": "en"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _run_jobs():
    from sqlalchemy import select

    from app.database.session import SessionLocal
    from app.models import Job
    from app.workers.worker import run_job

    with SessionLocal() as db:
        for job in db.execute(select(Job).where(Job.status == "queued")).scalars().all():
            run_job(job.id)


def test_upload_processing_and_reader(client, professor):
    payload = _upload_book(client)
    book_id = payload["book"]["id"]
    assert payload["job_id"]
    assert payload["book"]["status"] == "queued"

    _run_jobs()

    detail = client.get(f"/api/v1/books/{book_id}")
    assert detail.status_code == 200
    book = detail.json()
    assert book["page_count"] == 4
    assert book["status"] in {"ready", "needs_review"}
    assert book["sha256"]

    outline = client.get(f"/api/v1/books/{book_id}/outline").json()
    assert outline["page_count"] == 4
    assert len(outline["chapters"]) >= 2
    lesson_ids = [lesson["id"] for chapter in outline["chapters"] for lesson in chapter["lessons"]]
    assert lesson_ids

    page = client.get(f"/api/v1/books/{book_id}/pages/1")
    assert page.status_code == 200
    page_data = page.json()
    assert page_data["char_count"] > 20
    assert page_data["blocks"]

    image = client.get(f"/api/v1/books/{book_id}/pages/1/image")
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert image.content[:8] == b"\x89PNG\r\n\x1a\n"

    cover = client.get(f"/api/v1/books/{book_id}/cover")
    assert cover.status_code == 200

    original = client.get(f"/api/v1/books/{book_id}/file")
    assert original.status_code == 200
    assert original.content.startswith(b"%PDF-")

    search = client.get(f"/api/v1/books/{book_id}/search", params={"q": "mitochondria"})
    assert search.status_code == 200
    assert search.json()["total"] >= 1

    listing = client.get("/api/v1/books").json()
    assert listing["total"] == 1
    assert listing["items"][0]["has_cover"] is True


def test_book_workspace_isolation(client, professor):
    payload = _upload_book(client, title="Private Book")
    book_id = payload["book"]["id"]

    other = register(client, "intruder@example.edu", name="Intruder")
    assert other["workspace_id"]

    assert client.get(f"/api/v1/books/{book_id}").status_code == 404
    assert client.get(f"/api/v1/books/{book_id}/pages/1").status_code == 404
    assert client.get(f"/api/v1/books/{book_id}/file").status_code == 404
    assert client.get("/api/v1/books").json()["total"] == 0
    assert client.delete(f"/api/v1/books/{book_id}").status_code == 404


def test_metadata_archive_and_soft_delete(client, professor):
    payload = _upload_book(client, title="Archive Me")
    book_id = payload["book"]["id"]

    updated = client.patch(
        f"/api/v1/books/{book_id}",
        json={"title": "Renamed Book", "edition": "2nd", "language": "mixed"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Renamed Book"

    assert client.post(f"/api/v1/books/{book_id}/archive").json()["archived_at"]
    assert client.get("/api/v1/books").json()["total"] == 0
    assert client.get("/api/v1/books", params={"include_archived": True}).json()["total"] == 1

    assert client.delete(f"/api/v1/books/{book_id}").status_code == 200
    assert client.get(f"/api/v1/books/{book_id}").status_code == 404
    assert client.get("/api/v1/books", params={"include_archived": True}).json()["total"] == 0

    restored = client.post(f"/api/v1/books/{book_id}/restore")
    assert restored.status_code == 200
    assert client.get(f"/api/v1/books/{book_id}").status_code == 200
