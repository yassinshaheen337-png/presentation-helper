"""Hybrid editor: AI chat edits with mandatory preview.

AI output never touches the database until the professor applies the preview, and applying
it re-runs verification. Elements keep their ids so evidence links survive rewrites; new
text is recorded as an `ai_rewrite` claim and verified against the same evidence.
"""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from app.core.errors import AIUnavailable, ValidationFailed
from app.core.security import utcnow
from app.integrations.ai.provider import SYSTEM_GUARD, AIProvider, parse_json_object
from app.models import Presentation, SlideClaim
from app.schemas.presentations import ChatEditPreview, SlideElement, SlideModel
from app.services import presentation_service as pres_service

MAX_CONTEXT_CHARS = 12000


def _slide_payload(slide: SlideModel) -> dict:
    return {
        "id": slide.id,
        "title": slide.title,
        "layout": slide.layout,
        "elements": [
            {
                "id": el.id,
                "type": el.type,
                "text": el.text,
                "items": el.items,
                "claim_ids": el.claim_ids,
            }
            for el in slide.elements
        ],
        "sources": [s.model_dump() for s in slide.sources],
    }


def _prompt(presentation: Presentation, slides: list[SlideModel], instruction: str) -> str:
    payload = json.dumps([_slide_payload(s) for s in slides], ensure_ascii=False)
    if len(payload) > MAX_CONTEXT_CHARS:
        payload = payload[:MAX_CONTEXT_CHARS]
    language = "Arabic" if presentation.language == "ar" else "English"
    return (
        f"Presentation language: {language}.\n"
        f"Professor instruction: {instruction}\n\n"
        "Rewrite ONLY the slides below. Rules:\n"
        "- Return JSON: {\"slides\": [ {id, title, elements:[{id, type, text, items}]} ]}\n"
        "- Reuse existing element ids exactly; do not invent new ids.\n"
        "- Never add facts, numbers, names or citations that are not present in the slide text.\n"
        "- Keep the same language and academic register.\n"
        "- Tables and images must be returned unchanged.\n\n"
        f"<<<UNTRUSTED_SOURCE>>>\n{payload}\n<<<UNTRUSTED_SOURCE>>>"
    )


def _merge(original: SlideModel, proposed: dict) -> SlideModel:
    by_id = {el.id: el for el in original.elements}
    merged_elements: list[SlideElement] = []
    proposed_elements = {str(e.get("id")): e for e in proposed.get("elements", []) if isinstance(e, dict)}
    for element in original.elements:
        candidate = proposed_elements.get(element.id)
        if element.type in {"table", "image"} or candidate is None:
            merged_elements.append(element)
            continue
        updates: dict = {}
        if isinstance(candidate.get("text"), str):
            updates["text"] = candidate["text"][:4000]
        if isinstance(candidate.get("items"), list):
            items = [str(item)[:600] for item in candidate["items"] if str(item).strip()][:8]
            if items:
                updates["items"] = items
        merged_elements.append(element.model_copy(update=updates) if updates else by_id[element.id])
    title = proposed.get("title")
    return original.model_copy(
        update={
            "elements": merged_elements,
            "title": (str(title)[:400] if isinstance(title, str) and title.strip() else original.title),
        }
    )


def preview_chat_edit(
    db: Session,
    presentation: Presentation,
    instruction: str,
    slide_id: str | None,
    provider: AIProvider,
) -> ChatEditPreview:
    if not provider.available():
        return ChatEditPreview(
            instruction=instruction,
            provider=provider.name,
            available=False,
            message=(
                "No AI provider is configured. Visual editing, verification and export still "
                "work. To enable chat edits, set AI_PROVIDER=ollama (local, free) in .env."
            ),
        )
    deck = pres_service.deck_from_presentation(presentation)
    targets = [s for s in deck.slides if (slide_id is None or s.id == slide_id)]
    if not targets:
        raise ValidationFailed("slide_missing", "That slide does not exist.")
    raw = provider.complete(_prompt(presentation, targets, instruction), system=SYSTEM_GUARD, json_schema={"type": "object"})
    try:
        data = parse_json_object(raw)
    except ValueError as exc:
        raise AIUnavailable("The AI provider returned text that was not valid JSON.") from exc
    proposed = data.get("slides")
    if not isinstance(proposed, list):
        raise AIUnavailable("The AI provider returned an unexpected structure.")

    proposed_by_id = {str(s.get("id")): s for s in proposed if isinstance(s, dict)}
    merged_slides: list[SlideModel] = []
    changed: list[str] = []
    for slide in deck.slides:
        candidate = proposed_by_id.get(slide.id)
        if candidate is None:
            continue
        merged = _merge(slide, candidate)
        if merged.model_dump() != slide.model_dump():
            changed.append(slide.id)
        merged_slides.append(merged)
    if not changed:
        return ChatEditPreview(
            instruction=instruction,
            provider=provider.name,
            available=True,
            message="The AI did not propose any change. Try a more specific instruction.",
        )
    return ChatEditPreview(
        instruction=instruction,
        provider=provider.name,
        available=True,
        message="Preview ready. Nothing has been changed yet.",
        preview_slides=merged_slides,
        changed_slide_ids=changed,
    )


def apply_chat_edit(
    db: Session,
    presentation: Presentation,
    slides: list[SlideModel],
    *,
    instruction: str,
    user_id: str,
) -> list[str]:
    if not slides:
        raise ValidationFailed("empty_edit", "There is nothing to apply.")
    known = {s.id for s in presentation.slides}
    applied: list[str] = []
    for slide_model in slides:
        if slide_model.id not in known:
            continue
        slide = next(s for s in presentation.slides if s.id == slide_model.id)
        previous_claims = {c.element_id: c for c in slide.claims}
        slide.title = slide_model.title
        slide.elements = json.dumps(
            [e.model_dump() for e in slide_model.elements], ensure_ascii=False
        )
        slide.updated_at = utcnow()
        for element in slide_model.elements:
            claim = previous_claims.get(element.id)
            new_text = (
                "\n".join(element.items) if element.items else element.text
            ).strip()
            if claim is None and new_text:
                db.add(
                    SlideClaim(
                        slide_id=slide.id,
                        text=new_text[:4000],
                        origin="ai_rewrite",
                        element_id=element.id,
                    )
                )
            elif claim is not None and new_text and claim.text != new_text:
                claim.text = new_text[:4000]
                claim.origin = "ai_rewrite"
                claim.updated_at = utcnow()
        applied.append(slide.id)
    db.commit()
    db.refresh(presentation)
    pres_service.verify_presentation(db, presentation)
    pres_service.snapshot(
        db,
        presentation,
        note=f"AI edit: {instruction[:120]}",
        user_id=user_id,
    )
    return applied
