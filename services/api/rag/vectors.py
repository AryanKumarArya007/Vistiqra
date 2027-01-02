from .metrics import timed, event
from .progress import report
from .cache import VECTOR_DIR, load_json_cache, save_json_cache
from langchain_core.embeddings import Embeddings
import hashlib
from .cache import FORCE_REBUILD
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from functools import lru_cache
import json
import os
import shutil
import time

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
    with open(EMBEDDED_FILES_MANIFEST, "w", encoding="utf-8") as f:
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
            report("Embedding")
            fresh = self.model.embed_documents(list(missing))
            for text, vector in zip(missing, fresh, strict=True):
                vectors[text] = vector
                save_json_cache(missing[text], vector)
            report("Building search index")
        return [vectors[text] for text in texts]


@timed("embedding_index")
def dense_index(chunks):
    embeddings = CachedEmbeddings(embedding_model())
    # Chroma keys its client registry by path, not the current directory.
    directory = os.path.abspath(CHROMA_DB_DIR)
    start = time.time()
    if FORCE_REBUILD and os.path.exists(CHROMA_DB_DIR):
        print("FORCE_REBUILD=True — wiping existing Chroma database")
        shutil.rmtree(CHROMA_DB_DIR)

    if os.path.exists(CHROMA_DB_DIR) and os.listdir(CHROMA_DB_DIR):
        print("Existing Chroma database found")

        vectorstore = Chroma(persist_directory=directory, embedding_function=embeddings)

        embedded_hashes = load_embedded_files_manifest()

        new_chunks = [
            c for c in chunks if c.metadata.get("file_hash") not in embedded_hashes
        ]

        if new_chunks:
            new_file_count = len({c.metadata.get("file_hash") for c in new_chunks})

            print(
                f"Embedding {len(new_chunks)} new chunks from {new_file_count} new/changed file(s)..."
            )

            vectorstore.add_documents(new_chunks)

            embedded_hashes |= {c.metadata.get("file_hash") for c in new_chunks}

            save_embedded_files_manifest(embedded_hashes)

            print("New chunks embedded and saved")

        else:

            print("No new or changed files — nothing to embed")

    else:

        print("No database found")
        print("Creating new Chroma database...")

        vectorstore = Chroma.from_documents(
            documents=chunks, embedding=embeddings, persist_directory=directory
        )

        save_embedded_files_manifest({c.metadata.get("file_hash") for c in chunks})

        print("Database created and saved")

    print(f"Time taken: {time.time() - start:.2f} sec")

    retriever = vectorstore.as_retriever(
        search_type="mmr", search_kwargs={"k": 15, "fetch_k": 50}
    )
    return retriever
