"""Poll supply jobs concurrently (max 3). Run: python -m app.supply.worker"""
from __future__ import annotations

import concurrent.futures
import time

from app.database import SessionLocal
from app import models
from app.supply.logging_util import log_event
from app.supply.orchestrator import pick_pending_job_ids, step_job

MAX_WORKERS = 3


def _process_one(job_id: int) -> None:
    db = SessionLocal()
    try:
        job = (
            db.query(models.SupplyFulfillmentJob)
            .filter(models.SupplyFulfillmentJob.id == job_id)
            .first()
        )
        if job is not None:
            step_job(db, job)
    except Exception as exc:
        log_event(f"job {job_id} thread error: {exc}")
    finally:
        db.close()


def main() -> None:
    log_event("supply worker started")
    while True:
        db = SessionLocal()
        ids: list[int] = []
        try:
            ids = pick_pending_job_ids(db, limit=MAX_WORKERS)
        except Exception as exc:
            log_event(f"worker pick error: {exc}")
        finally:
            db.close()

        if ids:
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
                    list(ex.map(_process_one, ids))
            except Exception as exc:
                log_event(f"worker pool error: {exc}")
            log_event(f"processed {len(ids)} jobs")
        time.sleep(20)


if __name__ == "__main__":
    main()
