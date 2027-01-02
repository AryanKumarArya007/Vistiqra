from .metrics import timed, event
from .progress import report
from .cache import VECTOR_DIR, load_json_cache, save_json_cache
from langchain_core.embeddings import Embeddings
import hashlib
from .cache import FORCE_REBUILD, atomic
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from functools import lru_cache
import json
import os
import shutil

# Existing BGE indexes stay isolated. Rebuild from saved passages, never from pixels.
MODEL_NAME = "sentence-transformers/all-MiniLM-L12-v2"
DIMENSIONS = 384
CHROMA_DB_DIR = "./chroma_db_minilm_l12_v2"
EMBEDDED_FILES_MANIFEST = os.path.join(CHROMA_DB_DIR, "embedded_files.json")


def load_embedded_files_manifest():
    if os.path.exists(EMBEDDED_FILES_MANIFEST):
        try:
            with open(EMBEDDED_FILES_MANIFEST, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()


def save_embedded_files_manifest(file_hashes):
    os.makedirs(CHROMA_DB_DIR, exist_ok=True)
    with atomic(EMBEDDED_FILES_MANIFEST) as temp, open(
        temp, "w", encoding="utf-8"
    ) as f:
        json.dump(sorted(file_hashes), f)


@lru_cache(maxsize=1)
def embedding_model():
    options = dict(
        model_name=MODEL_NAME,
        encode_kwargs={"normalize_embeddings": True, "batch_size": 8},
    )
    try:
        model = HuggingFaceEmbeddings(
            **options, model_kwargs={"device": "cpu", "local_files_only": True}
        )
    except OSError:
        model = HuggingFaceEmbeddings(**options, model_kwargs={"device": "cpu"})
    # Use the full position window to retain the previous encoder's input coverage.
    model._client.max_seq_length = 512
    return model


class CachedEmbeddings(Embeddings):
    """Share exact passage vectors within one chat, never its query or index."""

    def __init__(self, model):
        self.model = model
        self.batch_status = None

    def embed_query(self, text):
        return self.model.embed_query(text)

    def embed_documents(self, texts):
        vectors = {}
        missing = {}
        for text in dict.fromkeys(texts):
            path = os.path.join(
                VECTOR_DIR, hashlib.sha256(text.encode()).hexdigest() + ".json"
            )
            cached = load_json_cache(path)
            if isinstance(cached, list) and len(cached) == DIMENSIONS:
                vectors[text] = cached
            else:
                missing[text] = path
        event("passages", reused=len(texts) - len(missing), fresh=len(missing))
        if missing:
            report(self.batch_status or "Embedding")
            fresh = self.model.embed_documents(list(missing))
            for text, vector in zip(missing, fresh, strict=True):
                vectors[text] = vector
                save_json_cache(missing[text], vector)
            if not self.batch_status:
                report("Building search index")
        return [vectors[text] for text in texts]


def _add_batches(store, embeddings, chunks, batch_size=64):
    """Resume interrupted imports by stable passage ID. Mark files complete only at the end."""
    total = len(chunks)
    for start in range(0, total, batch_size):
        batch = chunks[start : start + batch_size]
        ids = [doc.metadata["stable_id"] for doc in batch]
        existing = set(store.get(ids=ids, include=[])["ids"])
        missing = [(key, doc) for key, doc in zip(ids, batch) if key not in existing]
        if missing:
            embeddings.batch_status = (
                f"Embedding passages {start+1}–{start+len(batch)} of {total}"
                if total > batch_size
                else None
            )
            store.add_documents(
                [doc for _, doc in missing], ids=[key for key, _ in missing]
            )
        if total > batch_size:
            report(f"Indexed {start+len(batch)} of {total} passages")
    embeddings.batch_status = None


@timed("embedding_index")
def dense_index(chunks):
    embeddings = CachedEmbeddings(embedding_model())
    # Chroma keys its client registry by path, not the current directory.
    directory = os.path.abspath(CHROMA_DB_DIR)
    if FORCE_REBUILD and os.path.exists(directory):
        shutil.rmtree(directory)
    vectorstore = Chroma(persist_directory=directory, embedding_function=embeddings)
    try:
        known = load_embedded_files_manifest()
        pending = [c for c in chunks if c.metadata.get("file_hash") not in known]
        if pending:
            _add_batches(vectorstore, embeddings, pending)
            save_embedded_files_manifest(
                known | {c.metadata.get("file_hash") for c in pending}
            )
    except Exception:
        vectorstore._client.close()
        raise

    retriever = vectorstore.as_retriever(
        search_type="mmr", search_kwargs={"k": 15, "fetch_k": 50}
    )
    return retriever
