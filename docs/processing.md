# Document processing

The chat starts preparation after an upload batch finishes. Typing remains available. An early question waits on the current preparation job. Leaving the chat stops its browser polling. The backend can finish work already underway. A ready index is still required for every answer.

Two page workers can overlap requests. Rendering, table extraction and final assembly retain page order. Both workers share one request budget. Set `VISION_RPM` in the backend environment to override the default of 10. Provider limits may still apply. The pipeline retains the original page selection, 3× rendering, classification, OCR routing, vision prompts, embedding model and ranking.

Vision analysis starts with 2,048 output tokens. Only an explicit output limit of 1,000 rejecting 2,048 triggers the smaller request. A length cutoff requests a continuation with the original image and prior response. At most four response parts are accepted. An empty response, repeated part, filter event or unfinished last part stops indexing. A normal stop checks response completion, but cannot certify that the model read every detail correctly.

The model worker keeps weights in memory and opens one chat index at a time. Each local chat has private reusable page outputs, file extractions, chunks and vectors. Adding a file builds a separate index for the new file set. Cache entries are scoped to the configuration and code signature. Changing either can require reprocessing. Existing snapshots remain readable. The local cache disappears when its chat directory is erased or an ephemeral host resets. Only the original uploads and JSON snapshots use the optional remote storage.

## Three-document regression check

The Windows test used two PDFs and one DOCX from the same saved chat. The PDFs had 20 pages in total. All 11 images routed through the original vision path matched by hash. The other pages retained the existing text path.

| Test | Observed result |
| --- | --- |
| Original cold replay including imports | 93.34 s |
| Updated cold replay during other work | 124.45 s |
| Updated cold replay in isolation | 100.99 s |
| Add the original DOCX to the two indexed PDFs in the warm worker | 3.83 s, 77 vectors reused and one new vector |
| Add one small synthetic text file to a warm benchmark index | 2.94 s, 78 vectors reused and one new vector |
| Two tiny chats with the same filename and different contents | 31.42 s first load, 0.31 s switch, 0.11 s return |

The cold replay uses saved page results and a 0.5 second delay for each image. It performs local parsing, embedding, hybrid search and reranking. Each question uses its original wording with query expansion disabled. The test compares ordered top-five passage IDs and citation mappings for two referral questions and two project questions. All four matched. All 78 passages and metadata matched after sorting unordered entity labels. This measures retrieval consistency. Generation quality needs separate checks. These individual runs show no cold replay speedup.

The synthetic addition bypasses the UI and only exercises the indexing library. It does not change the three-file upload limit. The browser check used synthetic uploads and mocked HTTP responses. It verified one preparation loop, a queued early question, one answer request after readiness and cancellation of polling on chat change.

## Live provider check

The first live attempt produced five page results in about 584 seconds of indexing before the provider refused a 2,048-token output request. The resumed run used those five saved results. It completed three more images in about 362 seconds before the provider reported a daily token limit. Two pages used the smaller output allowance and continuations. The first five results predate the new completion checks. Neither attempt measured a complete cold run. Provider capacity remains a constraint on first uploads.

Combining the eight new outputs with the three original saved responses produced 83 passages. All four questions still included their expected file in the top five. Each ordered top-five list and citation mapping differed from the baseline. This mixed run cannot establish equivalent answer accuracy.

The separate two-PDF worker test started with the original saved page results and an empty vector cache. Adding the DOCX reproduced all 78 passages in order. The 3.83 second measurement excludes uploading, browser polling and answer generation.

## Repeating the measurement

Run from the repository root with cached model weights. Use a private saved version directory containing `mydir` and `chunks.json`. Replay also needs its corresponding cached page results. The output directory must be new. Keep all benchmark directories private because they contain document copies.

```powershell
python services/api/compare.py $version .local/replay-run --incremental
python services/api/compare.py $version .local/live-run --live
```

Only the second command sends page images to the configured vision service. It uses provider quota. Each version's `processing.jsonl` records stage timings, usage, waits, retries and cache activity without document contents. Concurrent waits overlap, so adding their durations overstates elapsed time.

To resume a benchmark, supply `--resume-pages` followed by the private page cache directory from a previous run on the same files. Use only trusted results from the same vision configuration. With `--live` the remaining images go to the provider. Without it the remaining images use original cached responses.
