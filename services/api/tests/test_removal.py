import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import jwt
from fastapi.testclient import TestClient
import main
import storage
from attachment_storage import detach, version


class Removal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.chat = "a" * 24
        self.folder = self.root / self.chat
        self.worker = Mock(folder=self.root / ("b" * 24) / "worker")
        self.a = dict(digest="1" * 64, name="red.txt")
        self.b = dict(digest="2" * 64, name="green.txt")
        self.docs = [
            dict(
                page_content=f["name"],
                metadata=dict(
                    file_hash=f["digest"][:16], source_file=f["name"], chunk_id=i
                ),
            )
            for i, f in enumerate([self.a, self.b])
        ]
        for obj, values in [
            (storage, dict(ROOT=self.root, BUCKET=None)),
            (main, dict(ROOT=self.root, worker=self.worker)),
        ]:
            self.enterContext(patch.multiple(obj, **values))

    def write(self, name, content="sample"):
        p = self.folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return p

    def test_remove_across_versions_and_preserve_survivors(self):
        old = self.write(version([self.a]) + "/chunks.json", json.dumps(self.docs[:1]))
        both = self.write(
            version([self.a, self.b]) + "/chunks.json", json.dumps(self.docs)
        )
        self.write(version([self.a, self.b]) + "/chroma_db_multi_docs/chroma.sqlite3")
        kept = self.write("uploads/" + self.b["digest"])
        gone = self.write("uploads/" + self.a["digest"])

        def caches(f):
            h = f["digest"][:16]
            v = hashlib.sha256(f["name"].encode()).hexdigest()
            return [
                self.write("shared/signature/" + s)
                for s in (
                    "vectors/" + v + ".json",
                    "pages/" + h + "/123.json",
                    "chunks/" + h + "-abc.pkl",
                    "documents/" + h + "-abc.pkl",
                )
            ]

        removed, kept_cache = caches(self.a), caches(self.b)
        detach(self.chat, self.a["digest"], [self.b], 1, self.worker)
        self.worker.stop.assert_not_called()
        self.assertTrue(
            all(not p.exists() for p in [gone, old.parent, both.parent, *removed])
        )
        self.assertTrue(all(p.exists() for p in [kept, *kept_cache]))
        filtered = json.loads(
            (self.folder / version([self.b]) / "chunks.json").read_text()
        )
        self.assertEqual([d["page_content"] for d in filtered], ["green.txt"])
        self.assertEqual(filtered[0]["metadata"]["chunk_id"], 0)
        gone.write_text("uploaded again")
        detach(self.chat, self.a["digest"], [self.b], 1, self.worker)
        self.assertTrue(gone.exists())

    def test_remote_retry_and_scope(self):
        cloud = {
            self.chat + "/uploads/" + self.a["digest"]: b"removed",
            self.chat + "/uploads/" + self.b["digest"]: b"kept",
            self.chat
            + "/"
            + version([self.a, self.b])
            + "/chunks.json": json.dumps(self.docs).encode(),
            "b" * 24 + "/uploads/" + self.a["digest"]: b"other",
        }

        def download(bucket, items, **kwargs):
            for name, p in items:
                if name in cloud:
                    p.write_bytes(cloud[name])

        def batch(bucket, add=(), delete=()):
            for path, name in add:
                cloud[name] = path.read_bytes()
            for name in delete:
                del cloud[name]

        with patch.object(storage, "BUCKET", "test"), patch.object(
            storage, "hub"
        ) as hub:
            hub.list_bucket_tree.side_effect = lambda *a, **kw: [
                SimpleNamespace(path=k) for k in cloud
            ]
            hub.download_bucket_files.side_effect = download
            hub.batch_bucket_files.side_effect = OSError("temporary outage")
            with self.assertRaises(OSError):
                detach(self.chat, self.a["digest"], [self.b], 1, self.worker)
            hub.batch_bucket_files.side_effect = batch
            detach(self.chat, self.a["digest"], [self.b], 1, self.worker)
            self.assertNotIn(self.chat + "/uploads/" + self.a["digest"], cloud)
            self.assertNotIn(
                self.chat + "/" + version([self.a, self.b]) + "/chunks.json", cloud
            )
            self.assertEqual(cloud[self.chat + "/uploads/" + self.b["digest"]], b"kept")
            self.assertEqual(cloud["b" * 24 + "/uploads/" + self.a["digest"]], b"other")
            self.assertNotIn(
                b"red.txt", cloud[self.chat + "/" + version([self.b]) + "/chunks.json"]
            )

    def test_signed_request_and_stale_prepare(self):
        p = self.write("uploads/" + self.a["digest"])
        self.worker.folder = self.folder / version([self.a])
        key = "test" * 10
        data = json.dumps(dict(digest=self.a["digest"], files=[], revision=1)).encode()
        with patch.dict(os.environ, SERVICE_SECRET=key, AI_API_KEY="test"):
            token = jwt.encode(
                dict(
                    op="detach",
                    chat=self.chat,
                    exp=time.time() + 60,
                    bodyHash=hashlib.sha256(data).hexdigest(),
                ),
                key,
                algorithm="HS256",
            )
            client = TestClient(main.app)
            headers = {"Authorization": "Bearer " + token}
            self.assertEqual(
                client.post("/detach", headers=headers, content=b"{}").status_code, 401
            )
            self.assertTrue(p.exists())
            self.assertEqual(
                client.post("/detach", headers=headers, content=data).status_code, 200
            )
            self.worker.stop.assert_called_once()
            self.assertFalse(p.exists())
            with self.assertRaises(main.HTTPException) as err:
                main.process_question({"files": [self.a], "revision": 0}, self.chat)
            self.assertEqual(err.exception.status_code, 409)
