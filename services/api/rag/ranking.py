from .metrics import timed
from .continuations import continuations
from .neighbors import get_dedup_key
from .neighbors import get_neighbor_stable_id
from .neighbors import get_page_neighbor
from .neighbors import get_parent_page
from functools import lru_cache
import time


@lru_cache(maxsize=1)
def reranker():
    from sentence_transformers import CrossEncoder

    name = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    options = dict(max_length=384, device="cpu")
    try:
        return CrossEncoder(name, local_files_only=True, **options)
    except OSError:
        return CrossEncoder(name, **options)


TOP_CONTEXT = 15


@timed("reranking")
def rank(query, docs, stable_id_to_chunk, parent_store, sections=None):
    rerank_start = time.time()

    pairs = [
        (query, sections.passage(doc) if sections else doc.page_content) for doc in docs
    ]

    scores = reranker().predict(pairs)

    print(f"Reranker Time: {time.time() - rerank_start:.2f} sec")

    ranked_docs = sorted(zip(docs, scores), key=lambda x: x[1], reverse=True)

    # PARENT-CHILD + NEIGHBOR RETRIEVAL
    # 1. Swap each top-5 child chunk → its parent (full page).
    # 2. For vision/diagram pages, also pull the prev and next PAGE
    #    neighbors so multi-page diagrams land together in context.
    # 3. For all pages, also pull prev/next CHUNK neighbors (existing
    #    behavior) to preserve sentence-level continuity.
    # Top-5 must-have keys are locked in regardless of expansion.

    expanded_docs = {}
    must_include_keys = set()

    for doc, score in ranked_docs[:5]:
        # --- 1. Parent retrieval ---
        parent = get_parent_page(doc, parent_store)
        parent_key = get_dedup_key(parent)
        expanded_docs[parent_key] = parent
        must_include_keys.add(parent_key)  # parent is must-have

        # keep the child itself too (it carries precise match context)
        expanded_docs[get_dedup_key(doc)] = doc
        must_include_keys.add(get_dedup_key(doc))

        stable_id = doc.metadata.get("stable_id")
        source_file = doc.metadata.get("source_file", "")
        page_no = doc.metadata.get("start_page", -1)
        is_vision = doc.metadata.get("is_vision_content", False)

        # --- 2. Chunk-level neighbors (existing behavior — kept) ---
        prev_chunk_id = get_neighbor_stable_id(stable_id, -1)
        if prev_chunk_id and prev_chunk_id in stable_id_to_chunk:
            neighbor = stable_id_to_chunk[prev_chunk_id]
            expanded_docs[get_dedup_key(neighbor)] = neighbor

        next_chunk_id = get_neighbor_stable_id(stable_id, +1)
        if next_chunk_id and next_chunk_id in stable_id_to_chunk:
            neighbor = stable_id_to_chunk[next_chunk_id]
            expanded_docs[get_dedup_key(neighbor)] = neighbor

        # --- 3. Page-level neighbors for vision/diagram pages ---
        if is_vision and page_no > 0:
            prev_page = get_page_neighbor(source_file, page_no, -1, parent_store)
            if prev_page:
                expanded_docs[get_dedup_key(prev_page)] = prev_page

            next_page = get_page_neighbor(source_file, page_no, +1, parent_store)
            if next_page:
                expanded_docs[get_dedup_key(next_page)] = next_page

    sorted_candidates = sorted(
        expanded_docs.values(),
        key=lambda x: (
            x.metadata.get("source_file", ""),
            x.metadata.get("start_page", 0),
            x.metadata.get("chunk_id", 0),
        ),
    )

    must_have = [d for d in sorted_candidates if get_dedup_key(d) in must_include_keys]
    rest = [d for d in sorted_candidates if get_dedup_key(d) not in must_include_keys]

    hits = [doc for doc, _ in ranked_docs[:5]]
    linked = continuations(hits, stable_id_to_chunk.values(), sections)
    if sections:
        linked.extend(sections.expand(hits, linked))
    linked_keys = {get_dedup_key(doc) for doc in linked}
    top_docs = linked + [
        doc for doc in must_have + rest if get_dedup_key(doc) not in linked_keys
    ]
    # Never cut a continuation or discard a ranked hit for a neighbor.
    top_docs = top_docs[: max(TOP_CONTEXT, len(linked_keys | must_include_keys))]
    # The expanded list is in document order. Keep relevance order separately
    # so a size retry does not simply drop files later in the alphabet.
    return top_docs, hits
