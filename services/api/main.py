"""Single-instance API. Next.js signs chat-specific requests after checking ownership."""

import os
import asyncio
from contextlib import suppress
from jobs import drive_jobs
import re
import time
import hashlib
import json
import threading
from collections import deque
from contextlib import asynccontextmanager
from dotenv import load_dotenv

load_dotenv()
import jwt
from fastapi import FastAPI, HTTPException, Request, Response
from preview import render_preview, cached_layout
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from storage import ROOT, put, restore, erase
from uploads import pages
from worker import Worker, WorkerFailure
from attachment_storage import detach, generation, version, stage_files

worker = Worker()
lock = threading.Lock()
demo_requests = deque()


@asynccontextmanager
async def lifespan(app):
    if os.getenv("DEMO_PRELOAD") == "1" and (
        os.getenv("AI_API_KEY") or os.getenv("GROQ_API_KEY")
    ):
        # Start the existing model process without blocking HTTP readiness.
        demo_question({"prepare_only": True})
    app.state.wake = asyncio.Event()
    runner = (
        asyncio.create_task(drive_jobs(app.state.wake))
        if os.getenv("SERVICE_SECRET")
        else None
    )
    try:
        yield
    finally:
        if runner:
            runner.cancel()
            with suppress(asyncio.CancelledError):
                await runner
        worker.stop()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("WEB_ORIGIN", "http://localhost:3000")],
    allow_methods=["POST"],
    allow_headers=["Authorization", "Content-Type"],
)


def secret():
    key = os.getenv("SERVICE_SECRET", "")
    if len(key) < 32:
        raise HTTPException(503, "Configure SERVICE_SECRET.")
    return key


def claims(request, operation):
    try:
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer "):
            raise jwt.InvalidTokenError()
        data = jwt.decode(
            auth[7:],
            secret(),
            algorithms=["HS256"],
            options={"require": ["exp", "chat", "op"]},
        )
        if (
            data["op"] != operation
            or not isinstance(data["chat"], str)
            or not re.fullmatch("[a-f0-9]{24}", data["chat"])
        ):
            raise jwt.InvalidTokenError()
        return data
    except (jwt.InvalidTokenError, TypeError, ValueError, OverflowError):
        raise HTTPException(401, "Permission expired. Try again.")


@app.post("/wake")
async def wake(request: Request):
    claims(request, "wake")
    request.app.state.wake.set()
    return {"ok": True}


@app.get("/health")
def health():
    return {"ok": True}


def save(data, body):
    name = data["name"]
    digest = hashlib.sha256(body).hexdigest()
    if digest != data["digest"]:
        raise HTTPException(400, "Upload changed. Retry.")
    try:
        count = pages(name, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)[:130])
    except Exception:
        raise HTTPException(400, "Unreadable or damaged file.")
    chat = data["chat"]
    with lock:
        if (
            (ROOT / (chat + ".deleted")).exists()
            or data["exp"] < time.time()
            or data.get("revision", 0) < generation(ROOT / chat)
        ):
            raise HTTPException(410, "Upload expired.")
        path = ROOT / chat / "uploads" / digest
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        put(path)
    file = dict(name=name, size=len(body), pages=count, digest=digest)
    return {
        "receipt": jwt.encode(
            dict(
                op="receipt",
                chat=chat,
                file=file,
                revision=data.get("revision", 0),
                exp=int(time.time()) + 300,
            ),
            secret(),
            algorithm="HS256",
        )
    }


@app.post("/upload")
async def upload(request: Request):
    data = claims(request, "upload")
    if type(data.get("bytes")) is not int or not 0 < data["bytes"] <= int(
        os.getenv("MAX_UPLOAD_BYTES", "104857600")
    ):
        raise HTTPException(413, "File exceeds the server upload limit.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > data["bytes"]:
            raise HTTPException(413, "File size changed. Retry the upload.")
        body.extend(chunk)
    if len(body) != data["bytes"]:
        raise HTTPException(400, "File size changed. Retry the upload.")
    return await run_in_threadpool(save, data, bytes(body))


@app.post("/preview")
def preview(request: Request):
    data = claims(request, "preview")
    chat, digest = data["chat"], data.get("digest", "")
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise HTTPException(400, "Invalid attachment.")
    root = ROOT / chat
    path = root / "uploads" / digest
    try:
        with lock:
            if (ROOT / (chat + ".deleted")).exists() or data.get(
                "revision", 0
            ) < generation(root):
                raise HTTPException(404, "Attachment no longer available.")
            restore(path)
            body = path.read_bytes()
        if data.get("original"):
            result = Response(body, media_type="application/octet-stream")
        else:
            result = render_preview(
                body,
                data["name"],
                data["page"],
                layout=data.get("layout", False),
                ocr=cached_layout(path, data["page"]),
            )
        result.headers["Cache-Control"] = "private, no-store"
        result.headers["X-Content-Type-Options"] = "nosniff"
        return result
    except HTTPException:
        raise
    except FileNotFoundError:
        raise HTTPException(404, "Attachment unavailable.")
    except Exception:
        raise HTTPException(
            422, "Unable to display this file. Download the original instead."
        )


async def signed_json(request, operation):
    # Verify the operation before buffering any request data.
    data = claims(request, operation)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 4 * 1024 * 1024:
            raise HTTPException(413, "Request too large.")
        raw.extend(chunk)
    if hashlib.sha256(raw).hexdigest() != data.get("bodyHash"):
        raise HTTPException(401, "Request verification failed.")
    try:
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError()
    except (ValueError, RecursionError):
        raise HTTPException(400, "Invalid request.")
    return data["chat"], body


@app.post("/ask")
async def ask(request: Request):
    chat, body = await signed_json(request, "ask")
    return await run_in_threadpool(process_question, body, chat)


@app.post("/demo")
async def demo(request: Request):
    _, body = await signed_json(request, "demo")
    return await run_in_threadpool(process_question, body, None)


def demo_question(body):
    folder = ROOT / "public-demo"
    warm = body.get("prepare_only")
    # Opening the demo must never evict a visitor's active upload.
    if warm and worker.folder and worker.folder != folder:
        return {"ready": False}
    folder.mkdir(parents=True, exist_ok=True)
    if not worker.start(folder):
        return {"pending": True}
    if warm:
        return {"ready": True}
    # The single service keeps timestamps only, never transcripts or account IDs.
    now = time.monotonic()
    while demo_requests and now - demo_requests[0] >= 86400:
        demo_requests.popleft()
    if len(demo_requests) >= int(os.getenv("DEMO_DAILY_QUESTIONS", "200")) or (
        len(demo_requests) >= 10 and now - demo_requests[-10] < 60
    ):
        raise HTTPException(429, "Live demo limit reached. Try a suggested question.")
    demo_requests.append(now)
    result = worker.ask(body["query"], body["history"])
    return {k: result[k] for k in ("text", "evidence") if k in result}


def process_question(body, chat):
    if not (os.getenv("AI_API_KEY") or os.getenv("GROQ_API_KEY")):
        raise HTTPException(
            503, "The AI service is unavailable. Please try again later."
        )
    if not lock.acquire(timeout=4):
        raise HTTPException(429, "The document worker is busy. Try again shortly.")
    try:
        if chat is None:
            return demo_question(body)
        root = ROOT / chat
        if (ROOT / (chat + ".deleted")).exists() or body.get(
            "revision", 0
        ) < generation(root):
            raise HTTPException(409, "Documents changed. Reload this chat.")
        folder = root / version(body["files"])
        try:
            stage_files(root, folder, body["files"])
        except ValueError as exc:
            raise HTTPException(400, "Invalid file.") from exc
        snapshot = folder / "chunks.json"
        if not snapshot.exists() and (body.get("indexed") or body.get("revision")):
            restore(snapshot, optional=True)
        if not worker.start(folder):
            # A different chat may still be using the single worker.
            # Its filename and progress belong only to its owner.
            progress = (
                worker.status
                if worker.folder == folder
                else "Waiting for the document worker"
            )
            return {"pending": True, "progress": progress}
        if not body.get("indexed"):
            put(snapshot)
        if body.get("prepare_only"):
            if body.get("release_when_ready"):
                # No immediately following answer needs this worker reserved.
                worker.last_progress = 0
            return {"ready": True}
        return worker.ask(body["query"], body["history"])
    except WorkerFailure as exc:
        print("Worker failure:", exc, flush=True)
        if exc.status == 413:
            raise HTTPException(
                413,
                "The AI provider rejected the size of the question and retrieved passages. Try a narrower question.",
            )
        if exc.kind == "IncompleteVision":
            raise HTTPException(
                503,
                "Vision analysis ended before the page was complete. Retry to resume from completed pages.",
            )
        if exc.kind == "VisionDailyLimit":
            raise HTTPException(
                429,
                "The vision model reached its daily token limit. Completed pages are cached locally. Retry when more tokens are available.",
            )
        if exc.kind == "VisionOutputLimit":
            raise HTTPException(
                429,
                "The vision model's output limit is too low for full page analysis. Check the model limits before retrying.",
            )
        if exc.status == 429:
            raise HTTPException(
                429, "The AI provider's rate limit was reached. Wait before retrying."
            )
        if exc.status and exc.status >= 500:
            raise HTTPException(
                503, f"The AI provider returned HTTP {exc.status}. Retry in a moment."
            )
        messages = {
            "AuthenticationError": "The AI service is unavailable. Please try again later.",
            "RateLimitError": "AI request limit reached. Wait a minute or try a smaller document.",
            "RequestEntityTooLargeError": "The retrieved context exceeds the AI provider's request size limit.",
            "APIConnectionError": "Cannot connect to the AI provider. Check the backend internet connection.",
            "NotFoundError": "AI model or endpoint unavailable. Check the configured model names.",
            "BadRequestError": "The AI provider rejected the request. Check the model and input size.",
            "UnicodeEncodeError": "A text encoding error interrupted processing. Check the Python backend.",
        }
        detail = messages.get(
            exc.kind, f"Failed during {exc.stage}. Check the Python backend log."
        )
        raise HTTPException(429 if exc.kind == "RateLimitError" else 503, detail)
    except (RuntimeError, TimeoutError, EOFError, OSError) as exc:
        print(
            "Worker failure",
            type(exc).__name__,
        )
        worker.stop()
        raise HTTPException(
            503,
            (
                "Processing stalled on one step. Retry to resume from the last cached page."
                if isinstance(exc, TimeoutError)
                else "Document storage or the Python worker is unavailable. Check the backend log."
            ),
        )
    finally:
        lock.release()


@app.post("/detach")
async def remove_attachment(request: Request):
    chat, body = await signed_json(request, "detach")
    return await run_in_threadpool(remove_signed, chat, body)


def remove_signed(chat, data):
    with lock:
        try:
            detach(chat, data["digest"], data["files"], data["revision"], worker)
        except Exception as exc:
            print("File removal failed:", type(exc).__name__, flush=True)
            raise HTTPException(
                503, "File removal incomplete. Retry to finish cleanup."
            )
    return {"removed": True}


@app.post("/remove")
def remove(request: Request):
    chat = claims(request, "remove")["chat"]
    with lock:
        ROOT.mkdir(parents=True, exist_ok=True)
        (ROOT / (chat + ".deleted")).touch()
        if worker.folder and worker.folder.parent == ROOT / chat:
            worker.stop()
        erase(chat)
    return {"removed": True}
