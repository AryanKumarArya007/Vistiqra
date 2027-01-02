"""One serial model process. Switch chat directories only between complete jobs."""

import os
import time
from pathlib import Path
from multiprocessing import get_context
from contextlib import redirect_stdout, redirect_stderr


def output_sink():
    # Even writes to NUL are encoded first. Windows' default code page
    # cannot represent the loader's arrows or many document filenames.
    return open(os.devnull, "w", encoding="utf-8", errors="backslashreplace")


class WorkerFailure(RuntimeError):
    """Only carry safe diagnostics across the worker boundary."""

    def __init__(self, stage, kind, status=None):
        detail = f" (HTTP {status})" if status else ""
        super().__init__(f"{stage}: {kind}{detail}")
        self.stage = stage
        self.kind = kind
        self.status = status


def run(folder, pipe):
    os.chdir(folder)
    os.environ["VISTIQRA_CACHE"] = "../shared"
    for key in ("SERVICE_SECRET", "HF_TOKEN"):
        os.environ.pop(key, None)
    with output_sink() as sink, redirect_stdout(sink), redirect_stderr(sink):
        stage = "model loading"
        try:
            from rag.metrics import timer

            with timer("model_imports"):
                import torch

                # Avoid oversubscribing laptop CPUs. Respect smaller host limits.
                torch.set_num_threads(min(4, torch.get_num_threads()))
                from rag.pipeline import KnowledgeBase
            from rag import progress

            stage = "document indexing"
            progress.send = pipe.send
            progress.report("Reading documents")

            def open_base():
                if Path.cwd().name == "public-demo":
                    return KnowledgeBase(demo=True)
                return KnowledgeBase(snapshot=Path("chunks.json"))

            base = open_base()
            pipe.send({"ready": True})
        except Exception as exc:
            pipe.send(
                {
                    "failure": type(exc).__name__,
                    "stage": stage,
                    "status": getattr(exc, "status_code", None),
                }
            )
            return
        while True:
            try:
                operation, payload = pipe.recv()
            except EOFError:
                return
            try:
                if operation == "load":
                    from rag.cache import ensure_cache

                    base.close()
                    base = None
                    os.chdir(payload)
                    ensure_cache()
                    progress.report("Reading documents")
                    base = open_base()
                    pipe.send({"ready": True})
                elif operation == "ask":
                    pipe.send(base.ask(*payload))
                else:
                    raise ValueError("Unknown worker command")
            except Exception as exc:
                code = getattr(exc, "status_code", None)
                pipe.send(
                    {
                        "failure": type(exc).__name__,
                        "stage": (
                            "answer generation"
                            if operation == "ask"
                            else "document indexing"
                        ),
                        "status": code if isinstance(code, int) else None,
                    }
                )


class Worker:
    process = None
    folder = None
    ready = False
    last_progress = 0.0
    last_requested = 0.0
    status = "Loading models"

    def stop(self):
        if self.process:
            self.process.terminate()
            self.process.join(5)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(5)
            self.pipe.close()
        self.process = self.folder = None
        self.ready = False

    def receive(self):
        if not self.pipe.poll(220):
            self.stop()
            raise TimeoutError()
        result = self.pipe.recv()
        if "failure" in result:
            # The answer loop remains alive after a provider error. Keep its
            # already loaded models and index available for the next question.
            if not self.ready:
                self.stop()
            raise WorkerFailure(
                result["stage"], result["failure"], result.get("status")
            )
        return result

    def start(self, folder):
        """Start once and poll the pipe without tying up the HTTP request."""
        if self.process and self.folder == folder:
            self.last_requested = time.monotonic()
            if not self.ready:
                self.poll_index()
                return self.ready
            if self.process.is_alive():
                return True
        if self.process and not self.ready:
            try:
                self.poll_index()
            except (WorkerFailure, EOFError, TimeoutError):
                self.stop()
        # Don't let an abandoned upload spend the entire vision allowance
        # while another chat is waiting. Only interrupt resumable extraction,
        # never a Chroma write or an answer in flight.
        if (
            self.process
            and not self.ready
            and self.last_requested
            and time.monotonic() - self.last_requested > 25
            and self.status in {
                "Waiting for vision capacity",
                "Reading scanned text",
                "Analyzing visual details",
            }
        ):
            self.stop()
        # Give the preparing chat time to send its answer request before
        # a competing poll replaces its freshly initialized index.
        # A preloaded demo has no pending upload to protect.
        if self.process and (
            not self.ready
            or (
                self.folder.name != "public-demo"
                and time.monotonic() - self.last_progress < 12
            )
        ):
            return False
        self.last_requested = time.monotonic()
        if self.process and self.process.is_alive():
            self.ready = False
            self.folder = folder
            self.status = "Opening chat index"
            self.last_progress = time.monotonic()
            self.pipe.send(("load", folder))
            return False
        self.stop()
        ctx = get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.folder = folder
        self.last_progress = time.monotonic()
        self.status = "Loading models"
        self.process = ctx.Process(target=run, args=(folder, child), daemon=False)
        self.process.start()
        child.close()
        return False

    def poll_index(self):
        while self.pipe.poll():
            event = self.receive()
            self.last_progress = time.monotonic()
            if event.get("ready"):
                self.ready = True
                return
            self.status = event["progress"]
        # Allow a long document to keep making progress, but free the
        # worker if an individual model load or page gets stuck.
        if time.monotonic() - self.last_progress > 480:
            self.stop()
            raise TimeoutError()

    def ask(self, query, history):
        self.last_progress = 0
        self.pipe.send(("ask", (query, history)))
        # The first semantic spreadsheet query can build a deferred dense index.
        result=self.receive()
        while "progress" in result:
            result=self.receive()
        return result
