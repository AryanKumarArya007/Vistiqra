"""Remove a single attachment under the API's serial worker lock."""

import hashlib
import json
import re
import shutil

import storage
from uploads import upload_extension


def version(files):
    return hashlib.sha256(str(files).encode()).hexdigest()[:20]


def generation(root):
    marker = root / "generation"
    if storage.BUCKET and not marker.exists():
        storage.restore(marker, optional=True)
        if not marker.exists():
            _write(marker, "0")
    return int(marker.read_text()) if marker.exists() else 0


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".pending")
    temp.write_text(text, encoding="utf8")
    temp.replace(path)


def stage_files(root, folder, files):
    """Stage by content ID, preserving the display names for extraction and citations."""
    dest = folder / "mydir"
    dest.mkdir(parents=True, exist_ok=True)
    manifest = dest / ".names"
    names = {}
    for file in files:
        digest, name = file["digest"], file["name"]
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("Invalid file identifier")
        names[digest + upload_extension(name)] = name
    if not manifest.exists():
        # Old indexes already have working copies named after the originals.
        existing = {p.name for p in dest.iterdir()}
        if existing and existing == set(names.values()):
            return
        _write(manifest, json.dumps(names))
    for key in names:
        original = root / "uploads" / key.split(".")[0]
        storage.restore(original)
        if not (dest / key).exists():
            shutil.copyfile(original, dest / key)


def _prune_cache(root, keep, vectors):
    for cache in (root / "shared").glob("*"):
        if not cache.is_dir():
            continue
        for kind in ("documents", "chunks", "vectors", "pages"):
            for entry in (cache / kind).glob("*"):
                if kind == "vectors":
                    retain = entry.name in vectors
                elif kind == "pages":
                    # Older flat page caches lack provenance and must be invalidated.
                    retain = entry.is_dir() and entry.name in keep
                else:
                    retain = entry.stem.split("-")[0] in keep
                if not retain:
                    if entry.is_dir():
                        shutil.rmtree(entry)
                    else:
                        entry.unlink()


def detach(chat, digest, files, revision, worker):
    if not re.fullmatch("[a-f0-9]{24}", chat) or not re.fullmatch(
        "[a-f0-9]{64}", digest
    ):
        raise ValueError("Invalid file identifier")
    root = storage.ROOT / chat
    if (storage.ROOT / (chat + ".deleted")).exists():
        return
    if generation(root) >= revision:
        storage.put(root / "generation")
        return
    if worker.folder and worker.folder.parent == root:
        worker.stop()

    keep = {f["digest"][:16]: f["name"] for f in files}
    retained_names = set(keep.values()) | {
        f["digest"] + upload_extension(f["name"]) for f in files
    }
    target = version(files)
    vectors = set()
    obsolete = []
    # Filter a complete snapshot before deleting mixed indexes. This lets the
    # remaining files reopen without repeating OCR, vision or text extraction.
    snapshots = storage.snapshot_versions(chat)
    versions = snapshots | {
        p.name for p in root.glob("*") if re.fullmatch("[a-f0-9]{20}", p.name)
    }
    replacement = None
    for key in sorted(versions):
        folder = root / key
        snapshot = folder / "chunks.json"
        if key in snapshots:
            storage.restore(snapshot, optional=True)
        try:
            docs = json.loads(snapshot.read_text("utf8")) if snapshot.exists() else []
        except (json.JSONDecodeError, UnicodeDecodeError):
            # A partial snapshot cannot be trusted. Keep the original uploads.
            docs = []
        remaining = []
        hashes = set()
        for doc in docs:
            meta = doc["metadata"]
            h = meta.get("file_hash")
            if h in keep and keep[h] == meta.get("source_file"):
                remaining.append(doc)
                hashes.add(h)
                vectors.add(
                    hashlib.sha256(doc["page_content"].encode()).hexdigest() + ".json"
                )
        if keep and hashes == keep.keys() and (replacement is None or key == target):
            replacement = remaining
        if (
            not docs
            or len(remaining) != len(docs)
            or any(
                p.name != ".names" and p.name not in retained_names
                for p in (folder / "mydir").glob("*")
            )
        ):
            obsolete.append(key)

    if replacement and target not in obsolete:
        for i, doc in enumerate(replacement):
            doc["metadata"]["chunk_id"] = i
        path = root / target / "chunks.json"
        if not path.exists():
            _write(path, json.dumps(replacement))
        storage.put(path)
    _prune_cache(root, keep, vectors)
    storage.remove_objects(chat, digest, [key for key in obsolete if key in snapshots])
    for key in obsolete:
        folder = root / key
        if folder.exists():
            shutil.rmtree(folder)
    (root / "uploads" / digest).unlink(missing_ok=True)
    # Last step makes retries safe, even after the same bytes are reuploaded.
    _write(root / "generation", str(revision))
    storage.put(root / "generation")
