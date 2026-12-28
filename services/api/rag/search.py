from .metadata import metadata_search
from .models import llm
from .neighbors import get_dedup_key
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from rank_bm25 import BM25Okapi
import time

multi_query_prompt = ChatPromptTemplate.from_template(
    """
Generate 2 different search queries that mean the same thing.

Original Question:
{question}

Return only the queries.
One per line.
"""
)


def generate_queries(question):

    chain = multi_query_prompt | llm | StrOutputParser()

    result = chain.invoke({"question": question})

    queries = [q.strip() for q in result.split("\n") if q.strip()]

    queries.insert(0, question)

    return list(set(queries))


def lexical_index(chunks):
    tokenized_chunks = [chunk.page_content.lower().split() for chunk in chunks]

    bm25 = BM25Okapi(tokenized_chunks)
    return bm25


def search(query, retriever, bm25, chunks):
    print("Retrieving context...")
    retrieval_start = time.time()

    # FIX: .invoke() is correct for newer LangChain; .get_relevant_documents() is deprecated
    # ==============================================================
    # VECTOR SEARCH
    # ==============================================================
    # Runs each expanded query through the MMR Chroma retriever and
    # merges results, deduplicating by stable_id before combining.
    query_gen_start = time.time()
    generated_queries = generate_queries(query)

    print("\nGenerated Queries:")

    for q in generated_queries:
        print("-", q)

    print(f"\nQuery Generation Time: " f"{time.time() - query_gen_start:.2f} sec")

    vector_docs = []

    for q in generated_queries:

        docs_for_query = retriever.invoke(q)

        vector_docs.extend(docs_for_query)

    unique_vector_docs = {}

    for doc in vector_docs:

        unique_vector_docs[get_dedup_key(doc)] = doc

    vector_docs = list(unique_vector_docs.values())

    # ==============================================================
    # BM25 SEARCH
    # ==============================================================
    # Scores all chunks with the pre-built BM25 index and returns
    # the top-10 lexically relevant chunks for keyword-heavy queries.

    query_tokens = query.lower().split()

    bm25_scores = bm25.get_scores(query_tokens)

    top_indices = sorted(
        range(len(bm25_scores)), key=lambda i: bm25_scores[i], reverse=True
    )[:10]

    bm25_docs = [chunks[i] for i in top_indices]

    # ==============================================================
    # METADATA SEARCH
    # ==============================================================
    # Applies the structured metadata scorer to catch numeric filters,
    # comparison operators, and diagram-path queries missed by dense retrieval.

    metadata_docs = metadata_search(query, chunks)

    print(f"Metadata Results: {len(metadata_docs)}")

    # ==============================================================
    # MERGE & DEDUPLICATE RESULTS
    # ==============================================================
    # Combines vector, BM25, and metadata results into one deduplicated
    # candidate pool (capped at 70) before passing to the re-ranker.

    balanced_docs = vector_docs[:45] + bm25_docs[:10] + metadata_docs[:10]

    unique_docs = {}
    for doc in balanced_docs:
        unique_docs[get_dedup_key(doc)] = doc

    docs = list(unique_docs.values())

    MAX_RERANK_CANDIDATES = 70
    if len(docs) > MAX_RERANK_CANDIDATES:
        docs = docs[:MAX_RERANK_CANDIDATES]

    print(f"\nVector Results: {len(vector_docs)}")
    print(f"BM25 Results: {len(bm25_docs)}")
    print(f"Metadata Results: {len(metadata_docs)}")
    print(f"Combined Results: {len(docs)}")

    print(f"Candidates Sent To Reranker: {len(docs)}")

    print(f"Retrieval Time: {time.time() - retrieval_start:.2f} sec")
    return docs
