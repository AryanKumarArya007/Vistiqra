"""Run in a fresh workspace against a previously indexed three-file collection."""

import os, sys, time, json, shutil, hashlib, contextlib
from pathlib import Path
from collections import Counter

source, out = [Path(p).resolve() for p in sys.argv[1:3]]
resume = (
    Path(sys.argv[sys.argv.index("--resume-pages") + 1]).resolve()
    if "--resume-pages" in sys.argv
    else None
)
live = "--live" in sys.argv
out.mkdir(parents=True, exist_ok=False)
shutil.copytree(source / "mydir", out / "mydir")
os.chdir(out)
os.environ.update(
    HF_HUB_OFFLINE="1",
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",
    ANONYMIZED_TELEMETRY="False",
)
os.environ["VISTIQRA_CACHE"] = str(out / "shared")
if not live:
    os.environ.update(AI_API_KEY="offline", AI_PROVIDER="groq")


def normalize(records):
    for item in records:
        meta = item["metadata"]
        if isinstance(meta.get("entities"), list):
            meta["entities"].sort()
    return records


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def record(**values):
    print(json.dumps(values), file=sys.__stdout__, flush=True)


start = time.monotonic()
with open(os.devnull, "w", encoding="utf8") as sink, contextlib.redirect_stdout(sink):
    from rag import vision, search
    from rag.pipeline import KnowledgeBase
    from rag.ranking import rank
    from rag.citations import references
    from rag.cache import hash_bytes
    import psutil

    calls = []
    if resume:
        from rag.cache import PAGE_CACHE_DIR

        for cached in resume.glob("*.json"):
            shutil.copyfile(cached, Path(PAGE_CACHE_DIR) / cached.name)

    # A newer worker keeps page outputs under the chat, separate from each
    # version. Only use the matching local pipeline signature or a legacy run.
    from rag.cache import CACHE_DIR

    shared = source.parent / "shared" / Path(CACHE_DIR).name / "pages"
    legacy = source / "cache" / "pages"

    def replay(path, layout=None):
        key = hash_bytes(Path(path).read_bytes())
        calls.append(key)
        time.sleep(0.5)
        page = legacy / (key + ".json")
        if not page.exists():
            page = shared / (key + ".json")
        return json.loads(page.read_text("utf8"))["text"]

    if not live:
        vision._smart_image_to_text_uncached = replay
    search.generate_queries = lambda q: [q]
    loaded = time.monotonic()
    record(import_seconds=round(loaded - start, 2))
    kb = KnowledgeBase(snapshot=Path("chunks.json"))
    ready = time.monotonic()
    records = json.loads(Path("chunks.json").read_text("utf8"))
    record(
        index_seconds=round(ready - loaded, 2),
        total_seconds=round(ready - start, 2),
        chunks=len(records),
        original_match=normalize(records)
        == normalize(json.loads((source / "chunks.json").read_text("utf8"))),
        sha=digest(records),
        replayed=len(calls),
        rss_mb=psutil.Process().memory_info().rss // 1048576,
    )
    for i, q in enumerate(
        [
            "Who wrote the Google referral message and what is the resume link?",
            "What is the Google job ID, application link and role?",
            "What is BUDDHI?",
            "What problem statement was Verisight created for?",
        ]
    ):
        docs = search.search(q, kb.retriever, kb.bm25, kb.chunks)
        context, hits = rank(q, docs, kb.by_id, kb.parents)
        record(
            query=i,
            top5=digest([d.metadata["stable_id"] for d in hits]),
            citations=digest(references(context)),
            source_hit=any(
                d.metadata["source_file"]
                .lower()
                .startswith(["google", "google", "buddhi", "neon"][i])
                for d in hits
            ),
        )

    kb.close()
    if "--incremental" in sys.argv:
        added = out / "addition"
        shutil.copytree(out / "mydir", added / "mydir")
        os.chdir(added)
        Path("mydir/extra.txt").write_text(
            "Additional test document about glaciers.", "utf8"
        )
        before = len(calls)
        then = time.monotonic()
        kb = KnowledgeBase(snapshot=Path("chunks.json"))
        elapsed = time.monotonic() - then
        events = [
            json.loads(line)
            for line in Path("processing.jsonl").read_text().splitlines()
        ]
        counts = next(e for e in events if e["stage"] == "passages")
        assert not any(
            e["stage"] in {"classify", "subtype", "analyze", "ocr"} for e in events
        )

        def evidence(items):
            return Counter(
                (item["metadata"]["stable_id"], item["page_content"]) for item in items
            )

        assert not (
            evidence(records)
            - evidence(json.loads(Path("chunks.json").read_text("utf8")))
        )
        record(
            add_seconds=round(elapsed, 2),
            reused=counts["reused"],
            fresh=counts["fresh"],
            replayed=len(calls) - before,
        )
        assert (
            len(calls) == before
            and counts["reused"] == len(records)
            and counts["fresh"] == 1
        )
        kb.close()
