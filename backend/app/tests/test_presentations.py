from __future__ import annotations

import io

from pptx import Presentation as PptxPresentation

from app.tests.pdf_factory import TEXT_BOOK_PAGES, make_pdf


def _prepare_book(client) -> tuple[str, list[str]]:
    from sqlalchemy import select

    from app.database.session import SessionLocal
    from app.models import Job
    from app.workers.worker import run_job

    response = client.post(
        "/api/v1/books",
        files={"file": ("book.pdf", make_pdf(TEXT_BOOK_PAGES), "application/pdf")},
        data={"title": "Cell Biology", "language": "en"},
    )
    assert response.status_code == 201, response.text
    book_id = response.json()["book"]["id"]
    with SessionLocal() as db:
        for job in db.execute(select(Job).where(Job.status == "queued")).scalars().all():
            run_job(job.id)
    outline = client.get(f"/api/v1/books/{book_id}/outline").json()
    lessons = [lesson["id"] for chapter in outline["chapters"] for lesson in chapter["lessons"]]
    assert lessons
    return book_id, lessons


def _create(client, lesson_ids, **overrides):
    config = {
        "title": "Cell Biology Lecture",
        "subtitle": "Unit 1",
        "language": "en",
        "academic_level": "undergraduate",
        "slide_count": 10,
        "theme": "academic_classic",
        "learning_objectives": ["Describe the plasma membrane"],
        "additional_instructions": "",
        "professor_name": "Dr. Layla",
        "university_name": "Test University",
        "citation_style": "page",
        "lesson_ids": lesson_ids[:2],
        "include_references_slide": True,
    }
    config.update(overrides)
    response = client.post("/api/v1/presentations", json=config)
    assert response.status_code == 201, response.text
    return response.json()


def test_generate_verify_and_export_pptx(client, professor):
    _, lessons = _prepare_book(client)
    presentation = _create(client, lessons)
    assert presentation["slide_count"] >= 3
    assert presentation["generation_mode"] == "deterministic"

    detail = client.get(f"/api/v1/presentations/{presentation['id']}")
    assert detail.status_code == 200
    slides = detail.json()["slides"]
    assert slides[0]["is_title_slide"] is True
    assert any(slide["sources"] for slide in slides[1:])

    report = client.get(f"/api/v1/presentations/{presentation['id']}/verification").json()
    assert report["summary"]["total"] > 0
    assert report["summary"]["verified"] > 0
    assert report["claims"]
    first_claim = report["claims"][0]
    assert first_claim["source_pages"]
    assert first_claim["method"] == "rule_check_v1"

    export = client.get(f"/api/v1/presentations/{presentation['id']}/export/pptx")
    assert export.status_code == 200, export.text
    assert export.headers["content-type"].startswith("application/vnd.openxmlformats")
    deck = PptxPresentation(io.BytesIO(export.content))
    assert len(deck.slides) >= 2

    source_pdf = client.get(
        f"/api/v1/presentations/{presentation['id']}/export/source-pdf"
    )
    assert source_pdf.status_code == 200
    assert source_pdf.content.startswith(b"%PDF-")


def test_tampered_claim_blocks_export_and_resolution_unblocks(client, professor):
    _, lessons = _prepare_book(client)
    presentation = _create(client, lessons)
    detail = client.get(f"/api/v1/presentations/{presentation['id']}").json()

    target_slide = next(
        slide
        for slide in detail["slides"]
        if any(el["type"] == "bullets" and el["claim_ids"] for el in slide["elements"])
    )
    bullets = next(
        el for el in target_slide["elements"] if el["type"] == "bullets" and el["claim_ids"]
    )
    bullets["items"][0] = "In 1985 Robert Hooke observed cork cells under a microscope."

    updated = client.patch(
        f"/api/v1/presentations/{presentation['id']}/slides/{target_slide['id']}",
        json={"elements": target_slide["elements"]},
    )
    assert updated.status_code == 200, updated.text

    report = client.get(f"/api/v1/presentations/{presentation['id']}/verification").json()
    statuses = {claim["status"] for claim in report["claims"]}
    assert "conflicting" in statuses
    assert report["summary"]["export_allowed"] is False

    blocked = client.get(f"/api/v1/presentations/{presentation['id']}/export/pptx")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "verification_blocked"
    assert blocked.json()["error"]["details"]["blocking_claims"]

    bad_claim = next(claim for claim in report["claims"] if claim["status"] == "conflicting")
    resolved = client.post(
        f"/api/v1/presentations/{presentation['id']}/claims/{bad_claim['id']}/resolve",
        json={"resolution": "accepted_with_edit", "note": "Checked against page 1", "new_text": None},
    )
    assert resolved.status_code == 200, resolved.text

    after = client.get(f"/api/v1/presentations/{presentation['id']}/verification").json()
    assert after["summary"]["export_allowed"] is True
    assert client.get(f"/api/v1/presentations/{presentation['id']}/export/pptx").status_code == 200


def test_editor_operations_and_versions(client, professor):
    _, lessons = _prepare_book(client)
    presentation = _create(client, lessons, slide_count=6)
    pid = presentation["id"]
    detail = client.get(f"/api/v1/presentations/{pid}").json()
    original_count = len(detail["slides"])

    added = client.post(f"/api/v1/presentations/{pid}/slides", json={"after_index": 0, "title": "New slide"})
    assert added.status_code == 200
    assert len(added.json()["slides"]) == original_count + 1

    order = [slide["id"] for slide in added.json()["slides"]]
    reversed_ids = list(reversed(order))
    reordered = client.post(f"/api/v1/presentations/{pid}/reorder", json={"slide_ids": reversed_ids})
    assert reordered.status_code == 200
    assert [s["id"] for s in reordered.json()["slides"]] == reversed_ids

    versions = client.get(f"/api/v1/presentations/{pid}/versions").json()
    assert versions
    restored = client.post(f"/api/v1/presentations/{pid}/versions/{versions[-1]['id']}/restore")
    assert restored.status_code == 200

    theme = client.patch(f"/api/v1/presentations/{pid}/theme", json={"theme": "modern_minimal"})
    assert theme.status_code == 200
    assert theme.json()["theme"] == "modern_minimal"

    deleted = client.delete(f"/api/v1/presentations/{pid}/slides/{restored.json()['slides'][-1]['id']}")
    assert deleted.status_code == 200
    assert len(deleted.json()["slides"]) == len(restored.json()["slides"]) - 1


def test_arabic_deck_export_has_rtl_paragraphs(client, professor):
    _, lessons = _prepare_book(client)
    presentation = _create(
        client,
        lessons,
        language="ar",
        title="محاضرة في علم الأحياء",
        theme="scientific_visual",
    )
    export = client.get(f"/api/v1/presentations/{presentation['id']}/export/pptx")
    assert export.status_code == 200, export.text
    import zipfile

    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        slide_xml = b"".join(
            archive.read(name) for name in archive.namelist() if name.startswith("ppt/slides/slide")
        )
    assert b'rtl="1"' in slide_xml
    assert b'typeface="' in slide_xml


def test_ai_features_report_unavailable_without_provider(client, professor):
    _, lessons = _prepare_book(client)
    presentation = _create(client, lessons)
    preview = client.post(
        f"/api/v1/presentations/{presentation['id']}/chat/preview",
        json={"instruction": "Simplify this slide"},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["available"] is False
    assert "AI" in body["message"]
