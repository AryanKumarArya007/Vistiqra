"""Isolate legacy relative paths and in-memory table state in a chat process."""

import os
from pathlib import Path
from multiprocessing import get_context
from contextlib import redirect_stdout, redirect_stderr


def output_sink():
    # Even writes to NUL are encoded first. Windows' default code page
    # cannot represent the loader's arrows or many document filenames.
    return open(os.devnull, "w", encoding="utf-8", errors="backslashreplace")


class WorkerFailure(RuntimeError):
    """Only carry safe diagnostics across the worker boundary."""

    def __init__(self, stage, kind):
        super().__init__(f"{stage}: {kind}")
        self.stage = stage
        self.kind = kind


def run(folder, pipe):
    os.chdir(folder)
    for key in ("SERVICE_SECRET", "HF_TOKEN"):
        os.environ.pop(key, None)
    with output_sink() as sink, redirect_stdout(sink), redirect_stderr(sink):
        stage = "model loading"
        try:
            from rag.pipeline import KnowledgeBase

            stage = "document indexing"
            base = KnowledgeBase(snapshot=Path("chunks.json"))
            pipe.send({"ready": True})
        except Exception as exc:
            pipe.send({"failure": type(exc).__name__, "stage": stage})
            return
        while True:
            try:
                q, history = pipe.recv()
            except EOFError:
                return
            try:
                pipe.send(base.ask(q, history))
            except Exception as exc:
                pipe.send({"failure": type(exc).__name__, "stage": "answer generation"})


class Worker:
    process = None
    folder = None

    def stop(self):
        if self.process:
            self.process.terminate()
            self.process.join(5)
            if self.process.is_alive():
                self.process.kill()
            self.pipe.close()
        self.process = self.folder = None

    def receive(self):
        if not self.pipe.poll(220):
            self.stop()
            raise TimeoutError()
        result = self.pipe.recv()
        if "failure" in result:
            self.stop()
            raise WorkerFailure(result["stage"], result["failure"])
        return result

    def start(self, folder):
        if self.folder == folder and self.process.is_alive():
            return
        self.stop()
        ctx = get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.folder = folder
        self.process = ctx.Process(target=run, args=(folder, child), daemon=False)
        self.process.start()
        child.close()
        self.receive()

    def ask(self, query, history):
        self.pipe.send((query, history))
        return self.receive()
