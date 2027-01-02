"""Build the portable read-only demo index offline, outside the request path."""

import json
import os
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "apps/web/public/demo"
OUTPUT = Path(__file__).with_name("demo.zip")


def build(snapshots):
    load_dotenv(ROOT / ".env")
    work = ROOT / ".local/demo-build"
    work.mkdir(parents=True, exist_ok=True)
    os.chdir(work)
    os.environ["VISTIQRA_CACHE"] = "cache"
    from rag.cache import hash_file
    from rag.text import load_csv
    from rag.tables import table_documents
    from langchain_core.documents import Document
    import fitz
    from rag.chunks import prepare
    from rag.vectors import MODEL_NAME, CachedEmbeddings, embedding_model
    import numpy as np

    known = {}
    if OUTPUT.exists():
        with ZipFile(OUTPUT) as archive:
            for row in json.loads(archive.read("chunks.json")):
                meta = row["metadata"]
                known.setdefault((meta["source_file"], meta["file_hash"]), []).append(
                    row
                )
    for path in snapshots:
        rows = {}
        for row in json.loads(path.read_text("utf8")):
            meta = row["metadata"]
            rows.setdefault((meta["source_file"], meta["file_hash"]), []).append(row)
        known.update(rows)
    chunks = []
    docs = []
    for path in sorted(SOURCES.iterdir()):
        cached = known.get((path.name, hash_file(path)))
        if cached:
            chunks.extend(cached)
        else:
            before = len(table_documents)
            if path.suffix == ".csv":
                pages = load_csv(str(path))
            elif path.name == "Shopping.png":
                # Reviewed transcription of this static UML diagram, including its edges.
                pages = [
                    Document(
                        page_content=(
                            "Online Shopping UML use case diagram. Web Customer is the general actor. "
                            "Registered Customer and New Customer specialize Web Customer. "
                            "Web Customer connects to View Items and Make Purchase. "
                            "Registered Customer connects to Checkout. New Customer connects to Client Register. "
                            "External actors: Authentication service, Identity Provider, Credit Payment Service and PayPal. "
                            "View Items connects to Authentication. Make Purchase connects to Identity Provider, "
                            "Credit Payment Service and PayPal. Checkout connects to Authentication and Identity Provider. "
                            "Client Register connects to Identity Provider."
                        ),
                        metadata={"page": 0, "vision_processed": True},
                    )
                ]
            else:
                with fitz.open(path) as pdf:
                    pages = [
                        Document(page_content=p.get_text(), metadata={"page": p.number})
                        for p in pdf
                    ]
            for page in pages + table_documents[before:]:
                page.metadata.update(source_file=path.name, file_hash=hash_file(path))
                for key in ("source", "source_path"):
                    if key in page.metadata:
                        page.metadata[key] = path.name
            docs.extend(pages)
    if docs:
        chunks.extend(
            dict(page_content=c.page_content, metadata=c.metadata)
            for c in prepare(docs)
        )
    for i, row in enumerate(chunks):
        row["metadata"]["chunk_id"] = i
    assert {c["metadata"]["source_file"] for c in chunks} == {
        f.name for f in SOURCES.iterdir()
    }
    embeddings = CachedEmbeddings(embedding_model())
    vectors = []
    for i in range(0, len(chunks), 8):
        batch = [c["page_content"] for c in chunks[i : i + 8]]
        vectors.extend(embeddings.embed_documents(batch))
        print("Embedded", len(vectors), "of", len(chunks), flush=True)
    with ZipFile(OUTPUT.with_suffix(".tmp"), "w", ZIP_DEFLATED) as archive:
        archive.writestr("model.txt", MODEL_NAME)
        archive.writestr("chunks.json", json.dumps(chunks))
        with archive.open("vectors.npy", "w") as out:
            np.save(out, np.asarray(vectors, dtype="float32"), allow_pickle=False)
    OUTPUT.with_suffix(".tmp").replace(OUTPUT)


if __name__ == "__main__":
    build([Path(s).resolve() for s in sys.argv[1:]])
