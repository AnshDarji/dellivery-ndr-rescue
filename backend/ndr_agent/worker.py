"""Two background threads: one keeps promises made to customers, one reads the TMS feed."""

import logging
import threading

from .service import Service

log = logging.getLogger("ndr_agent.worker")


class Worker:
    def __init__(self, service: Service, due_every: float = 15, poll_every: float = 300):
        self.service, self.stopping, self.poll_now = service, threading.Event(), threading.Event()
        jobs = [(service.run_due, due_every, self.stopping), (service.poll, poll_every, self.poll_now)]
        self.threads = [threading.Thread(target=self._repeat, args=job, daemon=True) for job in jobs]

    def start(self) -> None:
        for thread in self.threads:
            thread.start()

    def stop(self) -> None:
        self.stopping.set()
        self.poll_now.set()

    def _repeat(self, job, seconds: float, wake: threading.Event) -> None:
        while not self.stopping.is_set():
            try:
                job()
            except Exception as e:  # one bad round must not end the loop
                log.error("%s failed: %s", job.__name__, type(e).__name__)
            wake.wait(seconds)
            if wake is self.poll_now:
                wake.clear()
