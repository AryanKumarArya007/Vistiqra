def get_dedup_key(doc):
    """Stable cross-run identity for a chunk, for dedup/merge purposes.
    Falls back to chunk_id for any chunk embedded into Chroma before
    this fix was applied — do a one-time rebuild (delete cache/chunks/
    and chroma_db_multi_docs/, or set FORCE_REBUILD=True once) to
    backfill stable_id everywhere and retire this fallback."""
    return doc.metadata.get("stable_id") or f"legacy::{doc.metadata.get('chunk_id')}"


def get_neighbor_stable_id(stable_id, direction):
    """direction: -1 for the previous chunk, +1 for the next chunk.
    Returns None for table rows (no sequential-neighbor concept) or
    for the first/last chunk of a file — neighbors never cross into a
    different file."""
    if not stable_id:
        return None
    parts = stable_id.split("::")
    if len(parts) != 2:
        return None
    file_hash, local_idx_str = parts
    try:
        local_idx = int(local_idx_str)
    except ValueError:
        return None
    neighbor_idx = local_idx + direction
    if neighbor_idx < 0:
        return None
    return f"{file_hash}::{neighbor_idx}"


def get_parent_page(doc, parent_store):
    """
    Given a child chunk, return its parent (full-page) Document
    from parent_store.  Falls back to the child itself if the parent
    isn't found (e.g. table_row docs have no page parent).
    """
    parent_id = doc.metadata.get("parent_id")
    if parent_id and parent_id in parent_store:
        return parent_store[parent_id]
    return doc  # graceful fallback


def get_page_neighbor(source_file, page_no, direction, parent_store):
    """
    Returns the parent Document for the previous (direction=-1) or
    next (direction=+1) PAGE — not chunk — of the same file.
    Used to expand context for multi-page diagrams.
    """
    neighbor_page = page_no + direction
    pkey = f"{source_file}::{neighbor_page}"
    return parent_store.get(pkey)  # None if that page doesn't exist


def parents(chunks):
    _parent_candidates = {}  # key: (source_file, start_page)

    for c in chunks:

        pkey = (
            f"{c.metadata.get('source_file', '')}::{c.metadata.get('start_page', -1)}"
        )

        # pkey = (
        #     c.metadata.get("source_file", ""),
        #     c.metadata.get("start_page", -1)
        # )
        current = _parent_candidates.get(pkey)
        if current is None or len(c.page_content) > len(current.page_content):
            _parent_candidates[pkey] = c

    parent_store = _parent_candidates  # (source_file, start_page) → best Document
    return parent_store
