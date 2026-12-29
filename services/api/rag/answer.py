from .metrics import timed
from .citations import references
from .citations import render
from .models import llm
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
import time

system_message = SystemMessage(
    content="""You are a helpful RAG assistant.

Use only the provided context to answer.

If the answer cannot be found in the context, reply exactly:

I could not find that information in the document."""
)


@timed("answer")
def answer(query, top_docs, chat_history):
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

    raw_answer = response.content
    return render(raw_answer, citation_map), raw_answer
