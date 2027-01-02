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


def retry_delay(headers, exc, attempt):
    wait = seconds(headers.get("retry-after"))
    if wait > 0:
        return wait
    if getattr(exc, "status_code", None) == 429:
        # Some provider errors carry the reset duration only in the message.
        match = re.search(r"try again in\s+([0-9.hms]+)", str(exc), re.I)
        return (seconds(match[1].rstrip(".")) if match else 0) or 15 * 2**attempt
    return 2 * 2**attempt


class VisionDailyLimit(RuntimeError):
    status_code = 429


class VisionOutputLimit(RuntimeError):
    status_code = 429


def output_limit(exc):
    if getattr(exc, "status_code", None) != 429:
        return None
    match = re.search(
        r"output tokens per minute[^:]*:\s*Limit\s+(\d+),\s*Requested\s+(\d+)",
        str(exc),
        re.I,
    )
    if match and int(match[1]) < int(match[2]):
        return int(match[1])
    return None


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
        self.output_caps = {}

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
        model = kwargs.get("model")
        # Only reuse a provider-confirmed 1000-token cap for that same model.
        if (
            stage == "analyze"
            and kwargs.get("max_tokens") == 2048
            and self.output_caps.get(model) == 1000
        ):
            kwargs["max_tokens"] = 1000
        for attempt in range(4):
            self.reserve(stage)
            try:
                with timer(stage):
                    create = (
                        client
                        if callable(client) and not hasattr(client, "chat")
                        else client.chat.completions.with_raw_response.create
                    )
                    raw = create(**kwargs)
                    result = raw.parse()
                used = getattr(result.usage, "total_tokens", 0) or 0
                self.observe(stage, raw.headers, used)
                event("vision_usage", tokens=used)
                return result
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                event("vision_error", status=status, attempt=attempt + 1)
                limit = output_limit(exc)
                if limit:
                    if model and limit == 1000 and kwargs.get("max_tokens") == 2048:
                        self.output_caps[model] = limit
                    event("vision_output_limit", limit=limit)
                    raise VisionOutputLimit(limit) from exc
                if not transient(exc):
                    raise
                headers = getattr(getattr(exc, "response", None), "headers", {})
                delay = retry_delay(headers, exc, attempt)
                if (
                    status == 429
                    and delay > 120
                    and "tokens per day" in str(exc).lower()
                ):
                    event("vision_daily_limit", seconds=delay)
                    raise VisionDailyLimit() from exc
                if attempt == 3 or delay > 120:
                    raise
                event("vision_retry", status=status, seconds=delay)
                with self.lock:
                    self.blocked = max(self.blocked, self.clock() + delay + 0.1)


scheduler = Scheduler(int(os.getenv("VISION_RPM", "10")))
completion = scheduler.call
