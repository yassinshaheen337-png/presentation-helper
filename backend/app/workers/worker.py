from __future__ import annotations

import json
import logging
import signal
import sys
import time
from datetime import timedelta

from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.security import utcnow
from app.database.session import SessionLocal
from app.models import Book, Job
from app.services.processing import ProcessingError, process_book

logger = logging.getLogger("worker")

_running = True


def _handle_stop(signum, frame) -> None:  # type: ignore[no-untyped-def]
    global _running
    _running = False
    logger.info("Worker stop requested (signal %s)", signum)


def recover_stale_jobs(max_minutes: int = 30) -> int:
    cutoff = utcnow() - timedelta(minutes=max_minutes)
    with SessionLocal() as db:
        stale = list(
            db.execute(
                select(Job).where(
                    Job.status == "processing",
                    (Job.heartbeat_at.is_(None)) | (Job.heartbeat_at < cutoff),
                )
            ).scalars()
        )
        for job in stale:
            job.status = "queued"
            job.stage = "retry"
            job.error_code = "stale_job"
            job.error_message = "Job was interrupted; re-queued automatically."
        if stale:
            db.commit()
    return len(stale)


def claim_next_job() -> str | None:
    with SessionLocal() as db:
        candidate = db.execute(
            select(Job).where(Job.status == "queued").order_by(Job.created_at).limit(1)
        ).scalar_one_or_none()
        if candidate is None:
            return None
        result = db.execute(
            update(Job)
            .where(Job.id == candidate.id, Job.status == "queued")
            .values(
                status="processing",
                stage="starting",
                attempts=candidate.attempts + 1,
                started_at=utcnow(),
                heartbeat_at=utcnow(),
            )
        )
        db.commit()
        if result.rowcount != 1:
            return None
        return candidate.id


def run_job(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            return
        try:
            if job.job_type == "book_ingest":
                process_book(db, job)
            else:
                raise ProcessingError("unknown_job", f"Unknown job type: {job.job_type}")
        except ProcessingError as exc:
            db.rollback()
            _fail(db, job_id, exc.code, exc.message)
        except Exception:  # noqa: BLE001
            db.rollback()
            logger.exception("Job %s crashed", job_id)
            _fail(db, job_id, "internal_error", "Processing failed unexpectedly. See server logs.")


def _fail(db, job_id: str, code: str, message: str) -> None:
    job = db.get(Job, job_id)
    if job is None:
        return
    job.error_code = code
    job.error_message = message[:1000]
    job.heartbeat_at = utcnow()
    if job.attempts < job.max_attempts:
        job.status = "queued"
        job.stage = "retry"
        job.error_message = f"{message} (attempt {job.attempts}/{job.max_attempts})"
    else:
        job.status = "failed"
        job.stage = "failed"
        job.finished_at = utcnow()
        book = db.get(Book, job.book_id) if job.book_id else None
        if book is not None:
            book.status = "failed"
            book.status_detail = message[:400]
    db.commit()


def main() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    signal.signal(signal.SIGINT, _handle_stop)
    try:
        signal.signal(signal.SIGTERM, _handle_stop)
    except (AttributeError, ValueError):  # pragma: no cover - Windows specifics
        pass

    logger.info("Worker started")
    recovered = recover_stale_jobs()
    if recovered:
        logger.info("Recovered %s stale job(s)", recovered)
    idle_ticks = 0
    while _running:
        job_id = claim_next_job()
        if job_id:
            idle_ticks = 0
            logger.info("Processing job %s", job_id)
            run_job(job_id)
            continue
        idle_ticks += 1
        if idle_ticks % 60 == 0:
            logger.info("Worker idle; %s", json.dumps({"poll": settings.job_poll_seconds}))
        time.sleep(settings.job_poll_seconds)
    logger.info("Worker stopped")


if __name__ == "__main__":
    sys.exit(main())
