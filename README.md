# Vistiqra

**Ask questions across your files and open the evidence behind each answer.**

Vistiqra gives each conversation its own searchable collection of documents. Ask about a paragraph in a PDF, rank teams in a spreadsheet, or trace a connection in a diagram. Select a citation to inspect the source while you keep chatting.

[Demo walkthrough](#inside-the-demo) · [Features](#features) · [Architecture](#architecture) · [Mobile preview](docs/screenshots/mobile.png)

![Vistiqra landing page with a gold eclipse above layered mountains](docs/screenshots/landing.png)

## Inside the demo

Choose **Explore demo** on the landing page to open a temporary workspace with five public files. Each file has eight suggested questions. You can also type your own follow-up. Demo conversations are never added to your recent chats.

### Rank teams by average player value

The FIFA example groups 199 player records by team, sorts the averages, and shows the top three. The source link opens the spreadsheet so you can inspect the underlying records.

![FIFA demo showing Italy, Algeria and the Netherlands ranked by average market value, with the file library and suggested questions on either side](docs/screenshots/chat.png)

### Check an answer against a diagram

Which payment services connect to Checkout? The preview highlights the two services in the UML diagram. The answer also points out what the diagram leaves open, including the order of the steps.

![Vistiqra highlighting Checkout, Credit Payment Service and PayPal in the source diagram directly above the answer](docs/screenshots/diagram.png)

## Features

| Capability | What it does |
| --- | --- |
| Multi-file conversations | Keep related files together in one chat. Start another chat to search a different collection. |
| Document extraction | Read selectable text directly, use OCR for scans, and send visual regions for analysis when needed. |
| Table questions | Preserve merged headers and shared cells. Filter rows, calculate totals and averages, or rank groups using structured data. |
| Source previews | Open a cited page, row, or image region. Move, resize, or zoom the preview while composing a follow-up. |
| Background indexing | Queue a question after upload, switch chats, and watch progress in Recents. A green dot marks an unread answer. |
| Guest and saved chats | Start without an account. Sign in with Google or verified email to save a conversation and return to it later. |

**Supported files** include PDF, DOCX, PPTX, XLSX, CSV, TXT, HTML, JSON, XML, PNG, JPEG, WebP, BMP, and TIFF.

## Architecture

Next.js handles sessions, chat ownership, and the background job queue. FastAPI validates signed requests and coordinates a Python worker. MongoDB stores conversations and job state. The worker keeps a separate search index for each chat and uses retrieval-augmented generation (RAG) for open-ended questions.

```mermaid
flowchart TD
    UI["Next.js chat and document preview"] <--> Web["Next.js API and Better Auth"]
    Web <--> DB[("MongoDB · accounts, chats and jobs")]
    Web <-->|Signed requests| API["FastAPI"]
    UI -->|Signed file upload| API
    API <--> Files[("Chat files and index snapshots")]
    API --> Read["Python worker · text, tables, OCR and vision"]
    Read --> Rows["Structured rows"]
    Read --> Index["MiniLM vectors in Chroma, BM25 and metadata"]
    Rows --> Exact["Verified lookups and calculations"]
    Index --> Rank["Hybrid search and reranking"]
    Rank --> Answer["Groq or compatible model"]
    Exact --> Sources["Answer and source references"]
    Answer --> Sources
```

### How Vistiqra chooses evidence

- **Exact table questions** can skip generation. When the requested fields and values match unambiguously, Vistiqra reads the matching rows directly. A status shared across two rows applies to both. A blank cell stays blank unless the document explicitly merges it.
- **Open-ended questions** combine semantic matches from Chroma with BM25 keyword matches and metadata. A cross-encoder reranks the candidates. The pipeline can include neighboring passages and table continuations when the evidence spans pages.
- **Citations** map the answer back to the retrieved file and page. Where the evidence can be located, the preview highlights the passage, row, or image region. A citation identifies the source, but the reader still needs to check the interpretation.

## Explore the code

| Area | Implementation |
| --- | --- |
| Web application | [Chat workspace](apps/web/app/chat) · [Demo](apps/web/app/demo) · [Document previews](apps/web/components/attachment-preview.tsx) |
| Service layer | [FastAPI routes](services/api/main.py) · [Background jobs](apps/web/app/api/jobs/route.ts) · [Model worker](services/api/worker.py) |
| Retrieval | [Pipeline](services/api/rag/pipeline.py) · [Hybrid search](services/api/rag/search.py) · [Reranking](services/api/rag/ranking.py) |
| Structured data | [Cell spans and headers](services/api/rag/grid.py) · [Row matching](services/api/rag/quick_tables.py) · [Calculations](services/api/rag/csv_analysis.py) |
| Verification | [Python tests](services/api/tests) · [Web tests](apps/web/tests) |

## Scope and privacy

The current design uses one model worker, so large uploads can delay other requests. PDFs support up to 1,000 pages. Scanned pages and complex layouts can take longer to process, and Office previews can differ from the desktop application.

Live questions, relevant document excerpts, recent conversation history, and selected images may be sent to the configured AI provider. Use the public demo files to explore the app without sharing personal documents.
