"""Store only uploads and JSON search documents remotely, never executable caches."""

import os
import re
import shutil
from pathlib import Path
from huggingface_hub import HfApi

ROOT = Path(os.getenv("DATA_DIR", ".local")).resolve()
BUCKET = os.getenv("HF_BUCKET")
hub = HfApi(token=os.getenv("HF_TOKEN") or False)


def put(path):
    if BUCKET:
        hub.batch_bucket_files(BUCKET, add=[(path, path.relative_to(ROOT).as_posix())])


def restore(path, optional=False):
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if BUCKET:
        hub.download_bucket_files(
            BUCKET,
            [(path.relative_to(ROOT).as_posix(), path)],
            raise_on_missing_files=not optional,
        )
    if not optional and not path.exists():
        raise FileNotFoundError(path)


def snapshot_versions(chat):
    if not BUCKET:
        return set()
    return {
        item.path.split("/")[1]
        for item in hub.list_bucket_tree(BUCKET, prefix=chat + "/", recursive=True)
        if re.fullmatch(re.escape(chat) + r"/[a-f0-9]{20}/chunks\.json", item.path)
    }


def remove_objects(chat, digest, versions):
    if BUCKET:
        paths = {f"{chat}/uploads/{digest}"}
        paths.update(f"{chat}/{v}/chunks.json" for v in versions)
        existing = [
            item.path
            for item in hub.list_bucket_tree(BUCKET, prefix=chat + "/", recursive=True)
            if item.path in paths
        ]
        if existing:
            hub.batch_bucket_files(BUCKET, delete=existing)


def _chat_objects(chat):
    prefix = chat + "/"
    try:
        return [
            item.path
            for item in hub.list_bucket_tree(BUCKET, prefix=prefix, recursive=True)
            if hasattr(item, "size") and item.path.startswith(prefix)
        ]
    except Exception as exc:
        if getattr(getattr(exc, "response", None), "status_code", None) != 404:
            raise
        return []


def erase(chat):
    if not re.fullmatch("[a-f0-9]{24}", chat):
        raise ValueError("Invalid chat identifier")
    # Clear the entire local tree, including all index versions and shared vectors.
    path = ROOT / chat
    if path.is_dir():
        shutil.rmtree(path)
    if path.exists():
        raise OSError("Chat directory still exists")
    if BUCKET:
        paths = _chat_objects(chat)
        if paths:
            hub.batch_bucket_files(BUCKET, delete=paths)
            if _chat_objects(chat):
                raise OSError("Remote chat cleanup is pending")
