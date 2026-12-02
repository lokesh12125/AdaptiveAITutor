"""
app/worker.py
-------------
Runs queued background jobs (see app/jobs.py).

By default the API starts one worker thread inside its own process
(EMBEDDED_WORKER=true), so a single `uvicorn` command is enough. For larger
deployments, set EMBEDDED_WORKER=false on the API and run dedicated workers:

    python -m app.worker
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import threading
from typing import Optional

logger = logging.getLogger("ExplainGrade.worker")


class Worker:
    def __init__(self, worker_id: Optional[str] = None) -> None:
        self.worker_id = worker_id or f"{socket.gethostname()}:{os.getpid()}:{threading.get_ident()}"

    def run_once(self) -> bool:
        """Claim and run one job. Returns False when the queue is empty."""
        from app.jobs import claim_next, run_job

        job = claim_next(self.worker_id)
        if job is None:
            return False
        logger.info("Running job %s (%s) on %s", job.id, job.kind, self.worker_id)
        run_job(job)
        return True

    def run_forever(self, stop: threading.Event) -> None:
        from app.jobs import fail_stale_jobs
        from config import get_settings

        settings = get_settings()
        failed = fail_stale_jobs(settings.job_stale_seconds)
        if failed:
            logger.warning("Marked %d interrupted job(s) as failed.", failed)
        while not stop.is_set():
            try:
                busy = self.run_once()
            except Exception:  # database hiccup: keep the worker alive
                logger.exception("Worker loop error")
                busy = False
            if not busy:
                stop.wait(settings.job_poll_seconds)


_embedded: dict = {}


def start_embedded_worker() -> None:
    """Start the in-process worker thread (idempotent)."""
    if _embedded.get("thread") and _embedded["thread"].is_alive():
        return
    stop = threading.Event()
    thread = threading.Thread(target=Worker().run_forever, args=(stop,), name="job-worker", daemon=True)
    thread.start()
    _embedded.update(thread=thread, stop=stop)
    logger.info("Background job worker started.")


def stop_embedded_worker(timeout: float = 5.0) -> None:
    if _embedded.get("stop"):
        _embedded["stop"].set()
        _embedded["thread"].join(timeout)
        _embedded.clear()


def main() -> int:
    from config import get_settings
    from database.session import init_db

    logging.basicConfig(level=getattr(logging, get_settings().log_level.upper(), logging.INFO),
                        format="%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s")
    init_db()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    logger.info("Worker started; waiting for jobs.")
    Worker().run_forever(stop)
    logger.info("Worker stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
