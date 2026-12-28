from .cache import CHUNK_CACHE_DIR
from .cache import load_pickle_cache
from .cache import save_pickle_cache
from .metadata import extract_metadata
from .tables import table_documents
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
import os
import re

splitter = RecursiveCharacterTextSplitter(
    chunk_size=1200, chunk_overlap=250, separators=["\n\n", "\n", ". ", " ", ""]
)

vision_splitter = RecursiveCharacterTextSplitter(
    chunk_size=4000,
    chunk_overlap=400,
    separators=[
        "\n### ",  # Split on markdown headers first (PATH A, PATH B etc)
        "\n## ",
        "\n---\n",
        "\n\n",
        "\n",
        ". ",
        " ",
        "",
    ],
)


def clean_text(text: str) -> str:
    # Remove surrogate characters that ChromaDB's Rust backend can't handle
    return re.sub(r"[\ud800-\udfff]", "", text)


def chunk_single_document(doc):
    """
    Chunk one page/sheet/slide Document and tag it with metadata.
    Mirrors the original per-document chunking logic exactly — pulled
    into a function so it can be cached per source file below.
    """

    page_no = doc.metadata.get("page", 0) + 1

    is_vision = "[VISION ANALYSIS" in doc.page_content

    local_chunks = []

    # FIX 3: Always store full Vision output as summary chunk
    if is_vision:

        summary_chunk = Document(
            page_content=doc.page_content,
            metadata={
                **doc.metadata,
                "start_page": page_no,
                "end_page": page_no,
                "is_vision_content": True,
                "is_summary_chunk": True,
                "chunk_type": "vision_summary",
                "parent_id": f"{doc.metadata.get('source_file', 'Unknown')}::{page_no}",
                # "parent_id": (
                #     doc.metadata.get("source_file", "Unknown"),
                #     page_no
                # )
            },
        )

        local_chunks.append(summary_chunk)

        print(
            f"  [Chunking] Vision summary chunk added ({len(doc.page_content)} chars)"
        )

    # FIX 1: Use larger splitter for Vision content
    if is_vision:
        page_chunks = vision_splitter.split_documents([doc])
    else:
        page_chunks = splitter.split_documents([doc])

    for chunk in page_chunks:
        chunk.metadata["source_file"] = doc.metadata.get("source_file", "Unknown")
        chunk.metadata["start_page"] = page_no
        chunk.metadata["end_page"] = page_no
        chunk.metadata["is_vision_content"] = is_vision
        chunk.metadata["is_summary_chunk"] = False
        chunk.metadata["sheet_name"] = doc.metadata.get("sheet_name", "")
        chunk.metadata["parent_id"] = f"{chunk.metadata['source_file']}::{page_no}"

        # chunk.metadata["parent_id"] = (
        #     chunk.metadata["source_file"],
        #     page_no
        # )

        local_chunks.append(chunk)

    # Bake in cleaning + metadata now, so what gets cached is the
    # fully finished product (chunk_id is assigned later, globally,
    # after all files are merged together).
    for c in local_chunks:
        c.page_content = clean_text(c.page_content)
        c.metadata.update(extract_metadata(c.page_content))

    return local_chunks


def prepare(documents):
    docs_by_file = {}
    for doc in documents:
        key = doc.metadata.get("file_hash", "unknown")
        docs_by_file.setdefault(key, []).append(doc)

    chunks = []

    for file_hash, file_docs in docs_by_file.items():

        cache_path = os.path.join(CHUNK_CACHE_DIR, f"{file_hash}.pkl")

        cached_chunks = load_pickle_cache(cache_path)

        if cached_chunks is not None:
            print(
                f"  [cache] Chunk hit for file_hash={file_hash} ({len(cached_chunks)} chunks)"
            )
            chunks.extend(cached_chunks)
            continue

        file_chunks = []

        for doc in file_docs:
            file_chunks.extend(chunk_single_document(doc))

        # Stable, run-order-independent identity: same file content + same
        # position in that file's own chunk sequence → same ID forever,
        # regardless of folder walk order or which other files exist.
        for local_idx, c in enumerate(file_chunks):
            c.metadata["stable_id"] = f"{file_hash}::{local_idx}"

        save_pickle_cache(cache_path, file_chunks)

        chunks.extend(file_chunks)

    # ==============================================================
    # TABLE ROW DOCUMENT MERGE
    # ==============================================================
    # Appends per-row table Documents into the main chunks list exactly
    # once; stable_ids are assigned here so neighbor-retrieval and dedup
    # logic work correctly across runs (table rows have no sequential neighbor).
    # (table_documents were already cached as part of each file's
    # load_file() cache entry — nothing further to cache here)

    table_row_counter = {}

    for table_doc in table_documents:

        table_doc.metadata["start_page"] = table_doc.metadata["page"]

        table_doc.metadata["end_page"] = table_doc.metadata["page"]

        fh = table_doc.metadata.get("file_hash", "unknown")
        row_idx = table_row_counter.get(fh, 0)
        table_doc.metadata["stable_id"] = f"{fh}::table::{row_idx}"
        table_row_counter[fh] = row_idx + 1

        chunks.append(table_doc)

    for i, chunk in enumerate(chunks):

        chunk.page_content = clean_text(chunk.page_content)

        chunk.metadata["chunk_id"] = i

        if "tags" not in chunk.metadata:

            chunk.metadata.update(extract_metadata(chunk.page_content))

    print("Chunks cleaned of invalid unicode")
    return chunks
