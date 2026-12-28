# Pipeline baseline

The original local main3.py has 3,528 lines and SHA-256 F3FCEEB636581E52876060651E6BE80A0CEB8900890D3D66EF10E2B813C80D65. Keep the original out of source control.

The script requires GROQ_API_KEY and a mydir input directory. Neither was supplied. Live timings, ranking and generation comparisons are pending. Compare identical inputs using a separate working directory for each run.

| Stage | Original settings |
| --- | --- |
| Dense retrieval | BAAI/bge-large-en-v1.5, MMR 15 of 50 |
| Candidate merge | 45 dense, 10 BM25, 10 metadata, deduplicated |
| Reranking | ms-marco-MiniLM-L-6-v2, top five expanded to 15 context chunks |
| History | 20 messages including raw assistant responses |

Use a digital PDF, a scan and a spreadsheet. Ask for a specific number, a threshold filter and a missing fact. Compare source text, chunk count, result order, cited pages and abstention. Record peak RAM, cold start, first scan, first answer and follow-up latency. Repeat with two chats whose files share a name but contain different answers.
