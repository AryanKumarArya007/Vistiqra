"""Recover from oversized prompts without repeating search or image processing."""


def answer_with_fallback(generate, query, context, hits, history):
    try:
        return generate(query, context, history)
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        if status != 413 and not (
            status == 400 and getattr(exc, "code", None) == "context_length_exceeded"
        ):
            raise

        # Character counts are a packing heuristic, not a tokenizer. Keep
        # whole passages and leave room for the question and instructions.
        size = sum(len(doc.page_content) for doc in context)
        remaining = min(15000, size // 2)
        smaller = []
        seen = set()
        for hit in hits:
            key = hit.metadata.get("stable_id")
            linked = [
                doc
                for doc in context
                if key in doc.metadata.get("continuation_for", ())
            ]
            # Pack a match and its continuation as one unit.
            batch = [
                doc
                for doc in [hit, *linked]
                if doc.metadata.get("stable_id", id(doc)) not in seen
            ]
            length = sum(len(doc.page_content) for doc in batch)
            if length <= remaining or not smaller:
                smaller.extend(batch)
                seen.update(doc.metadata.get("stable_id", id(doc)) for doc in batch)
                remaining -= length
        if not smaller or sum(len(d.page_content) for d in smaller) >= size:
            raise

    # Rebuild DOC ids and citation mapping for this request. Do not recurse.
    return generate(query, smaller, history)
