"""Process-local failover for credentials on a single provider endpoint."""

import threading
import time

from .scheduler import output_limit, retry_delay


class PoolCoolingDown(RuntimeError):
    status_code = 429

    def __init__(self, delay):
        super().__init__(f"Try again in {delay:.2f}s")


class KeyPool:
    def __init__(self, clients, clock=time.monotonic, sleep=time.sleep):
        self.clients = clients
        self.clock, self.sleep = clock, sleep
        self.lock = threading.Lock()
        self.current = 0
        self.ready = [0.0] * len(clients)

    def call(self, request, max_wait=0):
        deadline = self.clock() + max_wait
        last = None
        for _ in range(2):
            for _ in self.clients:
                with self.lock:
                    now = self.clock()
                    index = min(
                        (
                            (self.current + i) % len(self.clients)
                            for i in range(len(self.clients))
                        ),
                        key=lambda i: max(now, self.ready[i]),
                    )
                    if self.ready[index] > now:
                        break
                    self.current = index
                try:
                    return request(self.clients[index])
                except Exception as exc:
                    status = getattr(exc, "status_code", None)
                    if status not in (429, 401) or output_limit(exc):
                        raise
                    last = exc
                    headers = getattr(getattr(exc, "response", None), "headers", {})
                    delay = 300 if status == 401 else retry_delay(headers, exc, 0)
                    with self.lock:
                        self.ready[index] = max(self.ready[index], self.clock() + delay)
                        if self.current == index:
                            self.current = (index + 1) % len(self.clients)
            with self.lock:
                next_time = min(self.ready)
            if next_time > deadline or not max_wait:
                break
            self.sleep(max(0, next_time - self.clock()))
            max_wait = 0
        if last is not None:
            raise last
        raise PoolCoolingDown(max(0, next_time - self.clock()))
