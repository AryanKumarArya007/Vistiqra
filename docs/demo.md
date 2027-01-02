# Interactive demo

Open `/demo` or choose **Explore demo** on the landing page. There is no shared login. The temporary demo profile is a display identity in the browser. Reset, leave or reload the page to clear the conversation. The demo never opens a MongoDB chat, saves messages in browser storage or adds items to Recents. It cannot add or change files.

## What is cached

- The five originals under `apps/web/public/demo` are public. Use only material suitable for anyone to download.
- The ten suggested questions in `apps/web/app/demo/examples.ts` have reviewed answers. They work without the Python service. They do not consume inference quota.
- `services/api/demo.zip` contains JSON passages and a NumPy matrix of normalized all-MiniLM-L12-v2 vectors and the encoder name. The Python service reads it directly. The web client does not download the embeddings. Only new search queries need embedding.
- A cold service may still need to load model weights. Opening the page requests a warm-up without replacing a different active chat. A custom question uses the regular hybrid retrieval, reranking and generation pipeline with the read-only vector index. The provider receives relevant passages, the question and recent conversation context. Provider retention policies still apply.

## Run and deploy

Docker starts the model worker in the background at API startup. Set `DEMO_PRELOAD=1` locally for the same behavior, or set it to `0` to defer model loading until use. No AI requests are made by preloading. The first custom question can still take longer when the host wakes from sleep.

Use the regular Next.js and Python startup commands in the README. Set the same `SERVICE_SECRET` on both services. The Python service uses the existing model settings. Set `API_URL` in the web app to the Python service address. There is no additional database or demo API key. The API Dockerfile includes the ZIP. Restart the Python service after updating the archive.

The single Python process allows 10 live demo questions per minute and defaults to 200 per rolling 24 hours across visitors. Change `DEMO_DAILY_QUESTIONS` in the Python environment to adjust the latter. Limits count attempts and reset on service restart. They are independent of regular account quotas. The two features share the same AI provider quota.

## Update the sample

From the repository root, run `python services/api/build_demo.py` in the project's Python environment with the embedding model available. Existing passages are reused by filename and content hash. To include newly processed full-vision PDF passages, pass trusted paths to the pipeline's local `chunks.json` snapshots as arguments. Only matching sample files are included. Without matching snapshots, the offline builder reads native PDF text. The shopping diagram has a reviewed transcription in the builder. Update it when replacing the diagram. The current spreadsheet preview expects an unquoted CSV with one record per line.

Review source labels, example answers and page references after changing any files. Run `python -m unittest discover -s services/api/tests -p test_demo.py` with `services/api` on PYTHONPATH or run the discovery command from that directory with `-s tests`. Check the five originals and the archive before publishing.
