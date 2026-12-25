"""One active Playwright checkout per supplier store (per worker process)."""
from __future__ import annotations

import threading

_REGISTRY = threading.Lock()
_STORE_LOCKS: dict[str, threading.Lock] = {}
_HOLDER_JOB: dict[str, int] = {}


def try_acquire_store_checkout(store_id: str, job_id: int | None = None) -> bool:
    sid = (store_id or "generic").strip() or "generic"
    with _REGISTRY:
        lock = _STORE_LOCKS.setdefault(sid, threading.Lock())
    if not lock.acquire(blocking=False):
        return False
    with _REGISTRY:
        if job_id is not None:
            _HOLDER_JOB[sid] = job_id
    return True


def release_store_checkout(store_id: str) -> None:
    sid = (store_id or "generic").strip() or "generic"
    with _REGISTRY:
        _HOLDER_JOB.pop(sid, None)
        lock = _STORE_LOCKS.get(sid)
    if lock is None:
        return
    try:
        lock.release()
    except RuntimeError:
        pass


def store_checkout_job_id(store_id: str) -> int | None:
    sid = (store_id or "generic").strip() or "generic"
    with _REGISTRY:
        return _HOLDER_JOB.get(sid)