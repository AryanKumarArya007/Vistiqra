"""Isolate legacy relative paths and in-memory table state in a chat process."""

import os
from pathlib import Path
from multiprocessing import get_context
from contextlib import redirect_stdout, redirect_stderr


def run(folder, pipe):
    os.chdir(folder)
    for key in ("SERVICE_SECRET", "HF_TOKEN"):
        os.environ.pop(key, None)
    with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
        try:
            from rag.pipeline import KnowledgeBase

            base = KnowledgeBase(snapshot=Path("chunks.json"))
            pipe.send({"ready": True})
        except Exception as exc:
            pipe.send({"failure": type(exc).__name__})
            return
        while True:
            try:
                q, history = pipe.recv()
            except EOFError:
                return
            try:
                pipe.send(base.ask(q, history))
            except Exception as exc:
                pipe.send({"failure": type(exc).__name__})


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
            raise RuntimeError(result["failure"])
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
