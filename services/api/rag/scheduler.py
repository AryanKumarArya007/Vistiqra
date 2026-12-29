"""One vision request budget per model worker, shared across page threads."""

from collections import deque
import os
import re
import threading
import time

from .metrics import event, timer
from .progress import report


def seconds(value):
    value = str(value or "").strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", value):
        return float(value)
    return sum(
        float(n) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
        for n, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|s|m|h)", value)
    )


def transient(exc):
    return getattr(exc, "status_code", None) in {408, 429, 500, 502, 503, 504} or type(
        exc
    ).__name__ in {"APIConnectionError", "APITimeoutError"}


class Scheduler:
    def __init__(self, rpm, clock=time.monotonic, sleep=time.sleep):
        self.rpm = max(1, rpm)
        self.clock, self.sleep = clock, sleep
        self.lock = threading.Lock()
        self.starts = deque()
        self.blocked = 0
        self.tokens = None
        self.reset = 0
        self.estimates = {}

    def reserve(self, stage):
        while True:
            with self.lock:
                now = self.clock()
                while self.starts and now - self.starts[0] >= 60:
                    self.starts.popleft()
                earliest = self.blocked
                if len(self.starts) >= self.rpm:
                    earliest = max(earliest, self.starts[0] + 60)
                need = self.estimates.get(stage, 1000)
                if self.tokens is not None and self.tokens < need:
                    earliest = max(earliest, self.reset)
                wait = earliest - now
                if wait <= 0:
                    self.starts.append(now)
                    if self.tokens is not None:
                        self.tokens = max(0, self.tokens - need)
                    return
            event("vision_wait", seconds=round(wait, 3))
            report("Waiting for vision capacity")
            self.sleep(wait)

    def observe(self, stage, headers, used):
        with self.lock:
            now = self.clock()
            if used:
                self.estimates[stage] = used
            remaining = headers.get("x-ratelimit-remaining-tokens")
            if remaining is not None and str(remaining).isdigit():
                self.tokens = int(remaining)
                self.reset = now + seconds(headers.get("x-ratelimit-reset-tokens"))
            if headers.get("x-ratelimit-remaining-requests") == "0":
                # Daily allowance refills gradually. Don't block on a full daily reset.
                self.blocked = max(self.blocked, now + 60)

    def call(self, client, stage, **kwargs):
        for attempt in range(4):
            self.reserve(stage)
            try:
                with timer(stage):
                    raw = client.chat.completions.with_raw_response.create(**kwargs)
                    result = raw.parse()
                used = getattr(result.usage, "total_tokens", 0) or 0
                self.observe(stage, raw.headers, used)
                event("vision_usage", tokens=used)
                return result
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                event("vision_error", status=status, attempt=attempt + 1)
                if status not in {408, 429, 500, 502, 503, 504} and type(
                    exc
                ).__name__ not in {"APIConnectionError", "APITimeoutError"}:
                    raise
                headers = getattr(getattr(exc, "response", None), "headers", {})
                delay = (
                    seconds(headers.get("retry-after"))
                    or (15 if status == 429 else 2) * 2**attempt
                )
                if attempt == 3 or delay > 120:
                    raise
                event("vision_retry", status=status, seconds=delay)
                with self.lock:
                    self.blocked = max(self.blocked, self.clock() + delay + 0.1)


scheduler = Scheduler(int(os.getenv("VISION_RPM", "10")))
completion = scheduler.call
