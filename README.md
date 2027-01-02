# Vistiqra

**Ask a question across your files, then check the answer against the original document without leaving the chat.**

![Vistiqra chat workspace with two matching spreadsheet rows highlighted above the answer, attached workbooks below it, and recent chats in the sidebar](docs/screenshots/workspace.png)

The West region reported **79,200** in sales. Where did that number come from? In the workspace above, the source preview highlights Harbor Point (**41,600**) and Sunset Hills (**37,600**) in the original worksheet. You can check the sum and ask a follow-up with both rows still in view.

[Workspace walkthrough](#workspace-walkthrough) · [Features](#features) · [Architecture](#architecture) · [Mobile workspace](docs/screenshots/mobile.png)

## Workspace walkthrough

### 1. Add the files you want to search

Start a new chat and use **Add files**, drag and drop, or paste from the clipboard. This conversation uses a sales workbook and a store directory. Each chat searches only its own attachments.

![New chat with Quarterly sales.xlsx and Store directory.xlsx attached and the first question ready to send](docs/screenshots/attachments.png)

### 2. Ask a question

Enter **“Total revenue by region”**. Vistiqra groups all eight sales records by region, calculates the totals, and links the result to the workbook. West has the highest revenue across the four regions.

![The chat displays all four regional totals and a source link to Quarterly sales.xlsx](docs/screenshots/chat.png)

### 3. Check the supporting rows

Ask **“List store and revenue where region is West”** and select **Quarterly sales.xlsx** under the answer. The [source preview](docs/screenshots/workspace.png) opens above the conversation and highlights the two matching rows. Drag the preview to reposition it, resize it, or zoom in to read a cell.

*Screenshots show the chat workspace with a sample account and fictional sales data. The table pipeline calculated the results from the attached workbook.*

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
| Web application | [Chat workspace](apps/web/app/chat) · [Document previews](apps/web/components/attachment-preview.tsx) |
| Service layer | [FastAPI routes](services/api/main.py) · [Background jobs](apps/web/app/api/jobs/route.ts) · [Model worker](services/api/worker.py) |
| Retrieval | [Pipeline](services/api/rag/pipeline.py) · [Hybrid search](services/api/rag/search.py) · [Reranking](services/api/rag/ranking.py) |
| Structured data | [Cell spans and headers](services/api/rag/grid.py) · [Row matching](services/api/rag/quick_tables.py) · [Calculations](services/api/rag/csv_analysis.py) |
| Verification | [Python tests](services/api/tests) · [Web tests](apps/web/tests) |

## Scope and privacy

The current design uses one model worker, so large uploads can delay other requests. PDFs support up to 1,000 pages. Scanned pages and complex layouts can take longer to process, and Office previews can differ from the desktop application.

Questions, relevant document excerpts, recent conversation history, and selected images may be sent to the configured AI provider. Only upload files you have permission to share.
