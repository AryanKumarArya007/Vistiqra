# Vistiqra

Ask questions across a collection of files and check answers against their sources. Each chat has its own documents, search index and conversation history.

Choose **Explore demo** on the homepage for a [temporary demo workspace](docs/demo.md) with five indexed files, instant examples and live follow-up questions. No sign-in or uploads are required.

![Vistiqra landing page](docs/screenshots/landing.png)

[Deployment guide](docs/deployment.md) · [Pipeline baseline](docs/baseline.md) · [Mobile preview](docs/screenshots/mobile.png)

## How it works

1. Add PDFs, spreadsheets, slides, text or images. Vistiqra extracts text, preserves table rows and routes visual content to OCR or a vision model.
2. Ask a question. The Python service combines Chroma vector search, BM25 keyword search and metadata matches. A cross-encoder ranks the candidates. Neighboring chunks and parent pages provide context.
3. Check the file and page labels. The pipeline checks citation IDs against the retrieved context. It cannot guarantee that every cited statement is correct.
4. Continue as a guest or choose **Save chat** and sign in. Recents retains the transcript and documents for follow-up questions.

Once the upload finishes, you can switch chats or refresh the page. A queued question runs automatically when its files are searchable. Reopen the original chat to see its progress or answer. Guests can return to unfinished work in the same tab until the temporary chat expires. Keep the tab open during the file transfer itself.

![Saved chat with two example files](docs/screenshots/chat.png)

The screenshot shows a local test with synthetic documents and a simulated model reply.

## Architecture

```mermaid
flowchart LR
  B[Browser] --> W[Next.js and Better Auth]
  W --> M[(MongoDB)]
  B -->|Signed upload| P[FastAPI]
  P -->|Signed background job requests| W
  W -->|Authorized question and history| P
  P --> S[(Private file storage)]
  P --> R[Isolated Python worker]
  R --> I[Chroma, BM25 and metadata]
  I --> C[Cross-encoder and context expansion]
  C --> L[Groq or compatible endpoint]
  L --> A[Citation validation]
  A --> W
```

| Location | Responsibility |
| --- | --- |
| [apps/web](apps/web) | Next.js, React, Tailwind, account forms, API routes and MongoDB |
| [services/api/main.py](services/api/main.py) | Signed requests, upload limits and worker lifecycle |
| [services/api/rag](services/api/rag) | Loaders, OCR, chunking, indexes, retrieval, generation and citations |
| [services/api/rag/pipeline.py](services/api/rag/pipeline.py) | KnowledgeBase orchestration and the 20-message model context |
| [services/api/tests](services/api/tests) | Upload, isolation and citation checks |

## Run locally

Use Python 3.12, Node.js 24 and MongoDB. The following PowerShell commands start from the repository root.

### 1. Set up the Python service

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path apps/web/.env)) { Copy-Item apps/web/.env.example apps/web/.env }
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r services/api/requirements.txt
```

Keep SERVICE_SECRET identical in the Python and Next.js environments. Restart both services together when updating the request signing protocol. Keep MAX_UPLOAD_BYTES identical as well. It defaults to 100 MiB per file to bound memory usage. The chat and demo routes accept up to 256 KiB of JSON metadata. The internal document service accepts up to 4 MiB for signed JSON including conversation history.

Enter your Groq key in the root **.env** as AI_API_KEY. Keep AI_PROVIDER set to groq to use the existing defaults. Add optional backup credentials in AI_API_KEY_2 through AI_API_KEY_6 in the same file. Restart the Python API after editing. All keys must belong to the configured provider and endpoint. Never put them in the web environment. Text and vision each advance through the keys on HTTP 429 or 401, skipping duplicates and cooling-down keys. Groq [limits](https://console.groq.com/docs/rate-limits) apply across an organization. When all keys are limited, text requests can wait up to 20 seconds for one more pass. Longer cooldowns can require resubmitting the question. Local MiniLM embeddings use no Groq quota. To use an OpenAI-compatible service, set AI_PROVIDER to openai and configure AI_BASE_URL, AI_TEXT_MODEL, AI_VISION_MODEL and AI_API_KEY. The endpoint must support chat and image input.

Generate three different secrets using the command below, once per secret.

```powershell
node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
```

Use one value for SERVICE_SECRET in **both** files. Put the other two in apps/web/.env as BETTER_AUTH_SECRET and CRON_SECRET. For local file storage leave HF_BUCKET and HF_TOKEN empty.

### 2. Configure the web app

Set MONGODB_URI in **apps/web/.env**, for example `mongodb://127.0.0.1:27017/vistiqra` for a running local instance. The database is required even for guests. To enable Google or verified email login, set up the corresponding credentials in the [account guide](docs/deployment.md#4-enable-accounts). Only configured methods appear.

### 3. Start both processes

Run this in the first terminal.

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --app-dir services/api --port 8000
```

Run this in a second terminal.

```powershell
Set-Location apps/web
npm.cmd ci
npm.cmd run dev
```

Open [Vistiqra](http://localhost:3000) and [check the API](http://localhost:8000/health). Try a short text document first. The first question initializes the OCR, embedding and reranking models. Initial model downloads require internet access and several GB of disk space.

### 4. Test or use the CLI

```powershell
Set-Location services/api
..\..\.venv\Scripts\python.exe -m unittest discover -s tests
```

From the repository root, run `python services/api/cli.py mydir` with the Python environment activated to query a local folder. Use a fresh working directory for each independent CLI collection because the command-line version retains local caches. Run `python services/api/benchmark.py` after model weights are cached to time local retrieval with simulated model calls.

## Limits and data handling

- Chats have no aggregate file count, byte or page caps. Daily quotas, file validation and hosting limits still apply. Sheets, slides and image frames count individually. Text and DOCX use an estimate of 3,000 characters per page. The web uploader accepts modern Office files. Convert legacy DOC and XLS before uploading, or use the CLI with local converters.
- Guests can ask 10 questions per session. Temporary chats expire after one hour of inactivity. Save in the same browser before expiry. Physical cleanup runs separately. See [cleanup scheduling](docs/deployment.md#5-check-the-release).
- Accounts can retain 10 chats and ask 30 questions per UTC day. Default shared caps are 200 successful questions and 60 upload tickets per day. Change them in apps/web/.env.
- A single Python worker processes one chat at a time. Switching chats or adding documents can require model startup and reindexing. This deployment targets a low-traffic demo.
- The server stores uploads and extracted text. Relevant images, questions, recent history and passages may go to the configured AI provider. Use non-sensitive samples. No API keys belong in Git.

## Verification

Local checks covered the Next.js production build, Python tests, multi-file upload, PDF and spreadsheet indexing, scan recognition, account verification, guest save, follow-ups, access isolation and deletion. Browser testing used temporary MongoDB and local substitutes for Groq and email delivery. See the [baseline and pending checks](docs/baseline.md) before deploying.
