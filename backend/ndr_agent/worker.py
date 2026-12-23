"""Two background threads: one keeps promises made to customers, one reads the TMS feed."""

import logging
import threading

from .service import Service

log = logging.getLogger("ndr_agent.worker")


class Worker:
    def __init__(self, service: Service, due_every: float = 15, poll_every: float = 300):
        self.service, self.stopping = service, threading.Event()
        self.threads = [threading.Thread(target=self._repeat, args=job, daemon=True) for job in ((service.run_due, due_every), (service.poll, poll_every))]

    def start(self) -> None:
        for thread in self.threads:
            thread.start()

    def stop(self) -> None:
        self.stopping.set()

    def _repeat(self, job, seconds: float) -> None:
        while not self.stopping.is_set():
            try:
                job()
            except Exception as e:  # one bad round must not end the loop
                log.error("%s failed: %s", job.__name__, type(e).__name__)
            self.stopping.wait(seconds)
