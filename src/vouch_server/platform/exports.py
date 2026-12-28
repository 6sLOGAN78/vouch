"""Best-effort background consumers. Only committed, newly finished jobs enter the queue."""

import queue
import threading
from collections.abc import Callable

from vouch_server.core.db import Database
from vouch_server.platform import logs


class Worker:
    def __init__(self, send: Callable[[str], None]) -> None:
        self.send = send
        self.pending: queue.Queue[str] = queue.Queue(maxsize=128)
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def submit(self, job_id: str) -> None:
        try:
            self.pending.put_nowait(job_id)
        except queue.Full:
            logs.log("export_queue_full", "warning")

    def _run(self) -> None:
        while not self.stopping.is_set() or not self.pending.empty():
            try:
                job_id = self.pending.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                self.send(job_id)
            except Exception:
                # An SDK exception can include credentials, response bodies or URLs.
                logs.log("job_export_failed", "warning", job_id=job_id)
            finally:
                self.pending.task_done()

    def close(self) -> None:
        self.stopping.set()
        self.thread.join(timeout=0.5)


def watch(db: Database) -> None:
    # Connection-local, rolled back with the job, and never backfills old private jobs.
    with db.tx() as c:
        c.execute("CREATE TEMP TABLE finished_jobs (id TEXT PRIMARY KEY)")
        c.execute("""CREATE TEMP TRIGGER on_finish AFTER UPDATE OF state ON jobs
                     WHEN NEW.state IN ('ACCEPTED','REJECTED','DONE','STOPPED','FAILED')
                         AND OLD.state != NEW.state
                     BEGIN INSERT OR IGNORE INTO finished_jobs VALUES (NEW.id); END""")


def dispatch(db: Database, workers: list[Worker]) -> None:
    if workers:
        with db.tx() as c:
            ids = c.execute("DELETE FROM finished_jobs RETURNING id").fetchall()
        for (job_id,) in ids:
            for worker in workers:
                worker.submit(job_id)
