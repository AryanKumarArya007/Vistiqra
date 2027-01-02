from .metrics import timed
from .citations import references
from .citations import render
from .evidence import capture
from .models import llm
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
import time

system_message = SystemMessage(
    content="""You are a helpful RAG assistant.

Use only the provided context to answer.

Write clear Markdown suited to the question. Respect any format the user requests.
- Lead with the direct answer. For a simple fact, use one short sentence.
- For multiple facts or features, use concise bullets with bold labels. Use numbered lists for ordered steps.
- For comparisons or records sharing fields, use a compact GitHub Markdown table with a header and separator row. Keep one row per item and citations inside the relevant cells.
- For explanations, use short paragraphs with one idea each. Add descriptive subheadings only when they help navigation. Leave blank lines between blocks.
- Use descriptive Markdown links for URLs supplied by the documents. Preserve their exact destinations.
- Keep reference IDs inline. The app displays sources separately. Never append a bibliography, source heading or filename citation.
- For table facts, match the identifier and every condition within one row. Never borrow values from a neighboring row or a different table. A blank means unspecified. If the row or column binding cannot be verified, say so.
- Read across page breaks. For a requested table or list, combine all relevant continuation blocks in page order. Include every matching row once, even when the heading appears only on the first page. Cite each row's own page. Keep unrelated tables separate.

If the answer cannot be found in the context, reply exactly:

I could not find that information in the document."""
)


@timed("answer")
def answer(query, top_docs, chat_history, *, evidence=None):
    citation_map = references(top_docs)
    context_parts = []
    for i, doc in enumerate(top_docs, start=1):
        doc_id = f"DOC{i}"
        page_info = (
            f"{doc.metadata.get('source_file','Unknown')} "
            f"| Page {doc.metadata.get('start_page','?')}"
        )
        chunk_id = doc.metadata.get("chunk_id", "?")

        context_parts.append(
            f"[{doc_id} | {page_info} | chunk {chunk_id}]\n"
            f"{doc.page_content.strip()}\n"
            f"[/{doc_id}]"
        )

    context = "\n\n---\n\n".join(context_parts)

    # Helpful debug log
    print(f"\nContext sent to LLM ({len(top_docs)} docs):")
    for i, doc in enumerate(top_docs, start=1):
        print(
            f"  DOC{i} → chunk {doc.metadata.get('chunk_id')} | "
            f"page {doc.metadata.get('start_page')} | "
            f"{len(doc.page_content)} chars"
        )

    messages = [system_message]

    # Previous conversation
    messages.extend(chat_history)

    # Current query + retrieved context
    # Build the valid doc ID list explicitly
    valid_doc_ids = list(citation_map.keys())  # e.g. ["DOC1","DOC2","DOC3"]
    valid_ids_str = ", ".join(valid_doc_ids)

    messages.append(
        HumanMessage(
            content=f"""You are a document Q&A assistant. Answer using ONLY the context below.

    STRICT CITATION RULES:
    - You may ONLY use these reference IDs: {valid_ids_str}
    - Place the ID in brackets immediately after the sentence that uses it: e.g. "The cost is ₹10 lakh [DOC2]."
    - Do NOT cite a DOC ID unless that exact document block contains the answer.
    - Do NOT invent, guess, or combine DOC IDs. If unsure, omit the citation.
    - For each cited fact, immediately after its [DOCn] add <support>one short verbatim supporting phrase from that block</support>. Copy a distinctive continuous span of 5–25 words exactly. These tags are private citation metadata. Omit tags if there is no exact text. Never interrupt a Markdown table with tags.
    - If the answer is not in the context, reply exactly: I could not find that information in the document.


     STRICT FILTERING RULES:
    - If the question asks for items matching a condition (e.g. rating > 8.5, price < 1000, year = 2023), apply that condition STRICTLY to every individual row or entry.
    - Compare each value numerically, not as text.
    - Do NOT include any row or entry that does not satisfy the condition exactly.
    - Do NOT round or approximate. A rating of 8.49 does NOT satisfy > 8.5.

    CONTEXT:
    {context}

    QUESTION:
    {query}"""
        )
    )

    print("Generating response...")

    llm_start = time.time()

    response = llm.invoke(messages)

    print(f"LLM Time: {time.time() - llm_start:.2f} sec")

    raw_answer, spans = capture(response.content, top_docs, query)
    if evidence is not None:
        evidence.extend(spans)
    return render(raw_answer, citation_map), raw_answer
