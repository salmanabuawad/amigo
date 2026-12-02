"""Background workers: a PostgreSQL job queue (FOR UPDATE SKIP LOCKED) plus a scheduler.

    python -m mks.worker            # worker + scheduler (run one or more; jobs are claimed atomically)
    python -m mks.worker --once     # drain the queue once (tests / cron)

Job kinds: sync_source · revalidate_rules · translate · expire_sweep · audit_retention
"""
from __future__ import annotations

import argparse
import logging
import os
import signal
import socket
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text, update

from . import audit
from .config import get_settings
from .db import SessionLocal
from .lifecycle import enqueue, make_translation, revalidate_rules
from .models import Job, JobStatus, KnowledgeSource, SourceStatus
from .pipeline import expire_sweep, reindex_source, sync_source

log = logging.getLogger("mks.worker")
_stop = False


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def claim(db) -> Job | None:
    job = db.scalar(select(Job).where(Job.status == JobStatus.queued, Job.run_after <= utcnow())
                    .order_by(Job.run_after, Job.id).limit(1).with_for_update(skip_locked=True))
    if job:
        job.status = JobStatus.running
        job.started_at = utcnow()
        job.attempts += 1
        job.result = {"worker": WORKER_ID}
        db.commit()
    return job


WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def recover_orphans() -> int:
    """Jobs left 'running' by a worker process on this host that no longer exists go back to the queue."""
    host = socket.gethostname()
    db = SessionLocal()
    try:
        n = 0
        for job in db.scalars(select(Job).where(Job.status == JobStatus.running)):
            owner = (job.result or {}).get("worker", "")
            h_, _, pid = owner.partition(":")
            if h_ != host or not pid.isdigit():
                continue
            try:
                os.kill(int(pid), 0)
                continue  # still alive
            except ProcessLookupError:
                pass
            except PermissionError:
                continue
            job.status, job.run_after, job.error = JobStatus.queued, utcnow(), "requeued: its worker stopped"
            n += 1
        db.commit()
        return n
    finally:
        db.close()


class PermanentJobError(RuntimeError):
    """A failure that retrying cannot fix (e.g. the provider's plan does not allow the request)."""


def run_job(db, job: Job) -> dict:
    p = job.payload or {}
    if job.kind == "sync_source":
        run = sync_source(db, job.source_id, trigger=p.get("trigger", "manual"), actor=job.requested_by,
                          file_ids=p.get("file_ids"))
        return {"sync_run": run.id, "status": run.status, "stats": run.stats}
    if job.kind == "reindex_source":
        return reindex_source(db, job.source_id, job.requested_by)
    if job.kind == "revalidate_rules":
        res = revalidate_rules(db, p["rule_ids"], job.requested_by)
        db.commit()
        return res
    if job.kind == "translate":
        t = make_translation(db, p["original_id"], p["language"], job.requested_by)
        db.commit()
        return {"translation_document_id": t.id}
    if job.kind == "expire_sweep":
        n = expire_sweep(db)
        db.commit()
        return {"expired": n}
    if job.kind == "avatar_generate":
        from . import avatar_gen
        try:
            if p.get("step") == "faces":
                out = {"faces": avatar_gen.generate_faces(db, p["description"], p["model"], p.get("count", 2),
                                                          job.requested_by)}
            else:
                out = {"clips": avatar_gen.generate_clips(db, p["face_id"], p["states"], job.requested_by,
                                                          p.get("lang", "he"))}
        except avatar_gen.GenError as e:
            if "Pro plan" in str(e) or "no ElevenLabs API key" in str(e) or "not found" in str(e):
                raise PermanentJobError(str(e)) from e
            raise RuntimeError(str(e)) from e
        audit.record(db, job.requested_by, f"avatar.generated_{p.get('step')}", "avatar", None, **out)
        db.commit()
        return out
    if job.kind == "welcome_video":
        from . import welcome
        out = welcome.generate_video(db, p["recording_id"], job.requested_by)
        audit.record(db, job.requested_by, "welcome.video_generated", "welcome_recording", p["recording_id"],
                     seconds=out["seconds"])
        db.commit()
        return out
    if job.kind == "audit_retention":
        n = audit.apply_retention(db)
        db.commit()
        return {"purged": n}
    raise ValueError(f"unknown job kind {job.kind}")


def process_one() -> bool:
    s = get_settings()
    db = SessionLocal()
    try:
        job = claim(db)
        if job is None:
            return False
        job_id = job.id
        try:
            result = run_job(db, job)
            db.rollback()
            job = db.get(Job, job_id)
            job.status, job.result, job.finished_at, job.error = JobStatus.done, result, utcnow(), None
        except Exception as e:  # noqa: BLE001
            log.exception("job %s failed", job_id)
            db.rollback()
            job = db.get(Job, job_id)
            job.error = f"{type(e).__name__}: {e}"[:4000]
            if job.attempts < s.job_max_attempts and not isinstance(e, PermanentJobError):
                job.status = JobStatus.queued
                job.run_after = utcnow() + timedelta(seconds=30 * 2 ** job.attempts)
            else:
                job.status, job.finished_at = JobStatus.failed, utcnow()
                if job.source_id:
                    db.execute(update(KnowledgeSource).where(KnowledgeSource.id == job.source_id)
                               .values(status=SourceStatus.error, last_sync_status="failed"))
        db.commit()
        return True
    finally:
        db.close()


def schedule_tick() -> int:
    """Enqueue due syncs and the daily maintenance jobs. Safe to run from several workers (advisory lock)."""
    db = SessionLocal()
    try:
        if not db.scalar(text("SELECT pg_try_advisory_xact_lock(7300302)")):
            return 0
        now = utcnow()
        due = list(db.scalars(select(KnowledgeSource).where(
            KnowledgeSource.enabled, KnowledgeSource.removed_at.is_(None),
            KnowledgeSource.sync_interval_minutes.is_not(None),
            (KnowledgeSource.next_sync_at.is_(None)) | (KnowledgeSource.next_sync_at <= now))))
        busy = set(db.scalars(select(Job.source_id).where(Job.kind == "sync_source",
                                                         Job.status.in_([JobStatus.queued, JobStatus.running]))))
        for src in due:
            if src.id in busy:  # its first or manual sync is still under way
                src.next_sync_at = now + timedelta(minutes=src.sync_interval_minutes)
                continue
            enqueue(db, "sync_source", {"trigger": "schedule"}, source_id=src.id)
            src.status = SourceStatus.queued
            # next_sync_at is set when the sync finishes; push it now so the tick does not re-enqueue
            src.next_sync_at = now + timedelta(minutes=src.sync_interval_minutes)
        for kind in ("expire_sweep", "audit_retention"):
            last = db.scalar(select(Job.created_at).where(Job.kind == kind).order_by(Job.id.desc()).limit(1))
            if last is None or last < now - timedelta(hours=24 if kind == "audit_retention" else 1):
                enqueue(db, kind)
        # jobs stuck in "running" (worker crashed) go back to the queue
        db.execute(update(Job).where(Job.status == JobStatus.running, Job.started_at < now - timedelta(hours=6))
                   .values(status=JobStatus.queued, error="requeued after worker timeout"))
        db.commit()
        return len(due)
    finally:
        db.close()


def drain() -> int:
    n = 0
    while process_one():
        n += 1
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--no-scheduler", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    s = get_settings()
    if args.once:
        if not args.no_scheduler:
            schedule_tick()
        log.info("processed %d job(s)", drain())
        return

    def stop(*_):
        global _stop
        _stop = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    last_tick = 0.0
    log.info("worker %s started; %d interrupted job(s) requeued", WORKER_ID, recover_orphans())
    while not _stop:
        if not args.no_scheduler and time.monotonic() - last_tick >= s.scheduler_tick_s:
            try:
                schedule_tick()
            except Exception:  # noqa: BLE001
                log.exception("scheduler tick failed")
            last_tick = time.monotonic()
        try:
            worked = process_one()
        except Exception:  # noqa: BLE001
            log.exception("worker loop error")
            worked = False
        if not worked:
            time.sleep(s.worker_poll_s)
    log.info("worker stopped")


if __name__ == "__main__":
    main()
