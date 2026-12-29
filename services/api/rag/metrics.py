"""Local performance trace. Only stage names, counts and durations are recorded."""

import json
import threading
import time
from contextlib import contextmanager
from functools import wraps

_lock = threading.Lock()


def event(stage, **counts):
    row = {"time": round(time.time(), 3), "stage": stage, **counts}
    with _lock:
        try:
            with open("processing.jsonl", "a", encoding="utf8") as out:
                out.write(json.dumps(row) + "\n")
        except OSError:
            pass


@contextmanager
def timer(stage):
    start = time.perf_counter()
    try:
        yield
    finally:
        event(stage, seconds=round(time.perf_counter() - start, 3))


def timed(stage):
    def decorate(fn):
        @wraps(fn)
        def measured(*args, **kwargs):
            with timer(stage):
                return fn(*args, **kwargs)

        return measured

    return decorate


def completion(client, stage, **kwargs):
    with timer(stage):
        result = client.chat.completions.create(**kwargs)
    event("vision_usage", tokens=getattr(result.usage, "total_tokens", 0))
    return result
