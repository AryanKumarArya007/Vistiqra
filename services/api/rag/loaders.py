from .metrics import timed
from .cache import file_key
from .cache import DOC_CACHE_DIR
from .progress import report
from .cache import hash_file
from .cache import load_pickle_cache
from .cache import save_pickle_cache
from .office import load_doc
from .office import load_docx
from .office import load_pptx
from .office import load_xls
from .office import load_xlsx
from .pdf import load_pdf_with_ocr
from .tables import table_documents
from .text import load_csv
from .text import load_html
from .text import load_json
from .text import load_txt
from .text import load_xml
from .vision import smart_image_to_text
from langchain_core.documents import Document
import os
import json
from pathlib import Path


def load_image(image_path):

    from PIL import Image, ImageSequence
    from tempfile import TemporaryDirectory
    from pathlib import Path

    docs = []
    with Image.open(image_path) as image, TemporaryDirectory() as tmp:
        for number, frame in enumerate(ImageSequence.Iterator(image)):
            path = Path(tmp) / f"page-{number}.png"
            if frame.mode in {"CMYK", "F", "I"}:
                frame = frame.convert("RGB")
            frame.save(path, format="PNG")
            docs.append(
                Document(
                    page_content=smart_image_to_text(str(path)),
                    metadata={"source": image_path, "page": number},
                )
            )
    return docs


def _load_file_uncached(file_path):

    extension = os.path.splitext(file_path)[1].lower()

    if extension == ".pdf":
        docs = load_pdf_with_ocr(file_path)

    elif extension == ".docx":
        docs = load_docx(file_path)

    elif extension == ".doc":
        docs = load_doc(file_path)

    elif extension == ".xlsx":
        docs = load_xlsx(file_path)

    elif extension == ".xls":
        docs = load_xls(file_path)

    elif extension == ".txt":
        docs = load_txt(file_path)

    elif extension == ".csv":
        docs = load_csv(file_path)

    elif extension == ".pptx":
        docs = load_pptx(file_path)

    elif extension == ".html":
        docs = load_html(file_path)

    elif extension == ".xml":
        docs = load_xml(file_path)

    elif extension == ".json":
        docs = load_json(file_path)

    elif extension in [".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"]:
        docs = load_image(file_path)

    else:
        return []

    # add source metadata

    filename = os.path.basename(file_path)

    for doc in docs:
        doc.metadata["source_file"] = filename

        doc.metadata["source_path"] = file_path

    return docs


@timed("file")
def load_file(file_path, display_name=None):
    """
    Cache-wrapped entry point. Keyed by the file's content hash, so an
    unchanged file skips OCR/Vision/table-extraction entirely on every
    run after the first. A changed file is reprocessed in full — but
    each individual page/image inside it still hits the per-image
    cache in smart_image_to_text() if that specific page is unchanged.
    """

    global table_documents

    display_name = display_name or os.path.basename(file_path)
    file_hash = hash_file(file_path)
    cache_path = os.path.join(DOC_CACHE_DIR, file_key(file_hash, display_name) + ".pkl")

    cached = load_pickle_cache(cache_path)
    if cached is not None:
        print(f"  [cache] Document hit for {os.path.basename(file_path)} ({file_hash})")
        table_documents.extend(cached["table_documents"])
        return cached["docs"]

    table_docs_before = len(table_documents)

    # A worker loads one file at a time, with parallel vision threads.
    from . import vision

    previous = vision.PAGE_CACHE_DIR
    try:
        vision.PAGE_CACHE_DIR = os.path.join(previous, file_hash)
        os.makedirs(vision.PAGE_CACHE_DIR, exist_ok=True)
        docs = _load_file_uncached(file_path)
    finally:
        vision.PAGE_CACHE_DIR = previous

    # Stamp the file hash onto every doc/table-row this file produced,
    # so downstream chunking and Chroma can tell which file a chunk
    # came from (used for per-file chunk caching and incremental embedding).
    file_table_docs = table_documents[table_docs_before:]
    for doc in [*docs, *file_table_docs]:
        doc.metadata["file_hash"] = file_hash
        doc.metadata["source_file"] = display_name
        if doc.metadata.get("table_title") == os.path.basename(file_path):
            doc.metadata["table_title"] = display_name

    save_pickle_cache(cache_path, {"docs": docs, "table_documents": file_table_docs})

    return docs


def load_folder(folder_path, strict=False):

    all_documents = []

    supported_extensions = {
        ".pdf",
        ".docx",
        ".doc",
        ".xlsx",
        ".xls",
        ".txt",
        ".csv",
        ".pptx",
        ".html",
        ".xml",
        ".json",
        ".png",
        ".jpg",
        ".jpeg",
        ".bmp",
        ".tif",
        ".tiff",
        ".webp",
    }

    for root, dirs, files in os.walk(folder_path):
        names = {}
        if strict and ".names" in files:
            names = json.loads((Path(root) / ".names").read_text("utf8"))
            files = [file for file in files if file != ".names"]
        for number, file in enumerate(files, 1):
            report(f"Reading file {number} of {len(files)}")
            extension = os.path.splitext(file)[1].lower()

            if extension not in supported_extensions:
                continue

            file_path = os.path.join(root, file)

            try:

                print(f"\nLoading {file}")

                before = len(table_documents)
                docs = load_file(file_path, names.get(file))
                if (
                    strict
                    and not any(d.page_content.strip() for d in docs)
                    and len(table_documents) == before
                ):
                    raise ValueError("No readable content")

                all_documents.extend(docs)

            except Exception as e:
                if strict:
                    raise

                print(f"Failed: {file} -> {e}")

    return all_documents
