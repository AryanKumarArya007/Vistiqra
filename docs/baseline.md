# Pipeline baseline

The original local main3.py has 3,528 lines and SHA-256 F3FCEEB636581E52876060651E6BE80A0CEB8900890D3D66EF10E2B813C80D65. Keep the original out of source control.

The original script requires GROQ_API_KEY and a mydir input directory. Neither was supplied. Live rankings and generation comparisons are pending. Compare identical inputs using a separate working directory for each run.

| Stage | Original settings |
| --- | --- |
| Dense retrieval | BAAI/bge-large-en-v1.5, MMR 15 of 50 |
| Candidate merge | 45 dense, 10 BM25, 10 metadata, deduplicated |
| Reranking | ms-marco-MiniLM-L-6-v2, top five expanded to 15 context chunks |
| History | 20 messages including raw assistant responses |

Use a digital PDF, a scan and a spreadsheet. Ask for a specific number, a threshold filter and a missing fact. Compare source text, chunk count, result order, cited pages and abstention. Record peak RAM, cold start, first scan, first answer and follow-up latency. Repeat with two chats whose files share a name but contain different answers.

## Local observations

One Windows run on cached model weights indexed a single text file in 50.3 seconds including imports. Retrieval and reranking took 0.30 and 0.17 seconds. Resident memory at the end was 2,196 MiB. These are development observations, not hosted performance or peak memory figures. Both query expansion and generation were simulated.

A separate run extracted a PDF and spreadsheet with a numeric row and recognized the heading on a synthetic scan. The first OCR prediction took 20.7 seconds. Paddle 3.3 rejected a oneDNN operator in the detector, so the OCR adapter uses the same model with that execution path disabled.

## Optimization candidates for review

Measure OCR initialization separately from embedding and reranking on a two-core host. Delaying OCR until the first image may benefit text-only chats but move the delay to the first scan. Test the first scan and text-only cold start together. Compare smaller embeddings only on a separate rebuilt index and check retrieval of the same pages. Model substitutions and retrieval changes require approval.

Live Groq quality, Google OAuth, external mail, Space cold starts, private bucket recovery and Docker image compatibility still require verification.
