"""Process-local status messages. Never include extracted document text."""

import threading

_lock = threading.Lock()
send = None


def report(label):
    if send is not None:
        with _lock:
            send({"progress": label})
