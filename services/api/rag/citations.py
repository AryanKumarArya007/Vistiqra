import re


def validate_and_clean_citations(
    raw_answer: str, citation_map: dict
) -> tuple[str, list]:
    """
    Returns (cleaned_answer, list_of_warnings).
    - Removes hallucinated DOC IDs not in citation_map.
    - Warns on any that were stripped.
    """
    valid_ids = set(citation_map.keys())
    found_ids = set(re.findall(r"\[DOC\d+\]", raw_answer))
    hallucinated = found_ids - {f"[{k}]" for k in valid_ids}
    warnings = []
    cleaned = raw_answer
    for bad_id in hallucinated:
        warnings.append(f"Stripped hallucinated citation: {bad_id}")
        cleaned = cleaned.replace(bad_id, "[⚠ unverified]")
    return cleaned, warnings


def references(top_docs):
    citation_map = {}

    for i, doc in enumerate(top_docs, start=1):

        doc_id = f"DOC{i}"

        citation_map[doc_id] = {
            "source_file": doc.metadata.get("source_file", "Unknown"),
            "start_page": doc.metadata.get("start_page", -1),
            "end_page": doc.metadata.get("end_page", -1),
        }
    return citation_map


def render(raw_answer, citation_map):
    final_answer, citation_warnings = validate_and_clean_citations(
        raw_answer, citation_map
    )

    if citation_warnings:
        print("\n⚠ CITATION WARNINGS:")
        for w in citation_warnings:
            print(" -", w)

    # ==============================================================
    # CITATION — DOC ID → PAGE REFERENCE REPLACEMENT
    # ==============================================================
    # Replaces internal [DOCn] placeholders in the LLM's answer with
    # human-readable [filename | Page X] or [filename | Pages X-Y] strings.

    for doc_id, info in citation_map.items():

        start_page = info["start_page"]
        end_page = info["end_page"]

        if start_page == end_page:

            citation = f"[{info['source_file']} | " f"Page {start_page}]"

        else:

            citation = f"[{info['source_file']} | " f"Pages {start_page}-{end_page}]"

        final_answer = final_answer.replace(f"[{doc_id}]", citation)
    return final_answer
