import hashlib
import json
import os
import pickle

from pathlib import Path
from tempfile import NamedTemporaryFile
from contextlib import contextmanager


FORCE_REBUILD = False


def cache_directory():
    # Relative paths follow the worker when it switches version directories.
    root = os.getenv("VISTIQRA_CACHE")
    if not root:
        return "cache"
    signature = hashlib.sha256()
    for name in ("AI_PROVIDER", "AI_BASE_URL", "AI_VISION_MODEL"):
        signature.update((os.getenv(name, "") + "\0").encode())
    for path in sorted(Path(__file__).parent.glob("*.py")):
        signature.update(path.read_bytes())
    return os.path.join(root, signature.hexdigest()[:24])


def file_key(content_hash, filename):
    return content_hash + "-" + hashlib.sha256(filename.encode()).hexdigest()[:16]


@contextmanager
def atomic(path):
    with NamedTemporaryFile(dir=Path(path).parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        yield name
        name.replace(path)
    finally:
        name.unlink(missing_ok=True)


CACHE_DIR = cache_directory()
VECTOR_DIR = os.path.join(CACHE_DIR, "vectors")
PAGE_CACHE_DIR = os.path.join(CACHE_DIR, "pages")  # per-image OCR/Vision LLM output
DOC_CACHE_DIR = os.path.join(
    CACHE_DIR, "documents"
)  # per-file Document list (post OCR/Vision/tables)
CHUNK_CACHE_DIR = os.path.join(
    CACHE_DIR, "chunks"
)  # per-file chunked + metadata-tagged output


def ensure_cache():
    for directory in (VECTOR_DIR, PAGE_CACHE_DIR, DOC_CACHE_DIR, CHUNK_CACHE_DIR):
        os.makedirs(directory, exist_ok=True)


ensure_cache()


def hash_file(file_path: str) -> str:
    """Content hash of a file on disk — used as the cache invalidation key.
    Based on content (not mtime), so copying/touching a file without
    changing it won't trigger reprocessing."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for block in iter(lambda: f.read(8192), b""):
            h.update(block)
    return h.hexdigest()[:16]


def hash_bytes(data: bytes) -> str:
    """Content hash of raw bytes — used for per-image/per-page caching."""
    return hashlib.sha256(data).hexdigest()[:16]


def load_json_cache(path):
    if FORCE_REBUILD or not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"  [cache] Failed to read {path}: {e}")
        return None


def save_json_cache(path, data):
    try:
        with atomic(path) as temp, open(temp, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception as e:
        print(f"  [cache] Failed to write {path}: {e}")


def load_pickle_cache(path):
    if FORCE_REBUILD or not os.path.exists(path):
        return None
    try:
        with open(path, "rb") as f:
            return pickle.load(f)
    except Exception as e:
        print(f"  [cache] Failed to read {path}: {e}")
        return None


def save_pickle_cache(path, data):
    try:
        with atomic(path) as temp, open(temp, "wb") as f:
            pickle.dump(data, f)
    except Exception as e:
        print(f"  [cache] Failed to write {path}: {e}")


if FORCE_REBUILD:
    print("FORCE_REBUILD=True — all caches will be ignored this run")
