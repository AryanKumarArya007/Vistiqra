import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from fastapi.testclient import TestClient
import jwt
import numpy as np

import main


class Demo(unittest.TestCase):
    def test_preload_starts_without_generating_an_answer(self):
        worker = Mock(folder=None)
        worker.start.return_value = False
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            main, "ROOT", Path(tmp)
        ), patch.object(main, "worker", worker), patch.dict(
            os.environ, DEMO_PRELOAD="1", AI_API_KEY="offline"
        ):
            with TestClient(main.app) as client:
                self.assertEqual(client.get("/health").status_code, 200)
                worker.start.assert_called_once_with(Path(tmp) / "public-demo")
                worker.ask.assert_not_called()
            worker.stop.assert_called_once()

    def test_search_reuses_vectors_for_each_source(self):
        from rag.demo import DemoIndex

        with patch("rag.demo.embedding_model") as model:
            index = DemoIndex()
            sources = {}
            for i, doc in enumerate(index.chunks):
                sources.setdefault(doc.metadata["source_file"], i)
            for name, i in sources.items():
                model.return_value.embed_query.return_value = index.vectors[i]
                hits = index.invoke("probe")
                self.assertEqual(hits[0].metadata["source_file"], name)
            model.return_value.embed_documents.assert_not_called()

    def test_demo_is_read_only_and_requires_its_own_ticket(self):
        key = "t" * 40
        worker = Mock(folder=None)
        worker.start.side_effect = [False, True, True]
        worker.ask.return_value = {"text": "answer", "raw": "internal"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            main, "ROOT", Path(tmp)
        ), patch.object(main, "worker", worker), patch.dict(
            os.environ, SERVICE_SECRET=key, AI_API_KEY="offline"
        ), patch.object(
            main, "put"
        ) as store, patch.object(
            main, "restore"
        ) as restore:
            client = TestClient(main.app)

            def post(op="demo", **body):
                token = jwt.encode(
                    dict(
                        op=op,
                        chat="b" * 24,
                        exp=time.time() + 60,
                        bodyHash=hashlib.sha256(json.dumps(body).encode()).hexdigest(),
                    ),
                    key,
                    algorithm="HS256",
                )
                return client.post(
                    "/demo",
                    content=json.dumps(body).encode(),
                    headers={"Authorization": "Bearer " + token},
                )

            self.assertEqual(post("ask").status_code, 401)
            self.assertEqual(post(prepare_only=True).json(), {"pending": True})
            self.assertEqual(post(prepare_only=True).json(), {"ready": True})
            worker.ask.assert_not_called()
            history = [
                {"role": "user", "text": "first"},
                {"role": "assistant", "text": "response"},
            ]
            self.assertEqual(
                post(query="follow up", history=history, files=["private"]).json(),
                {"text": "answer"},
            )
            worker.ask.assert_called_once_with("follow up", history)
            worker.start.assert_called_with(Path(tmp) / "public-demo")
            worker.folder = Path("active-chat")
            self.assertEqual(post(prepare_only=True).json(), {"ready": False})
            self.assertEqual(worker.start.call_count, 3)
            store.assert_not_called()
            restore.assert_not_called()
            self.assertFalse(list(Path(tmp).rglob("*.*")))

    def test_index_matches_public_files(self):
        api = Path(__file__).resolve().parents[1]
        files = api.parents[1] / "apps/web/public/demo"
        expected = {
            f.name: hashlib.sha256(f.read_bytes()).hexdigest()[:16]
            for f in files.iterdir()
        }
        self.assertEqual(len(expected), 5)
        from rag.vectors import DIMENSIONS, MODEL_NAME

        with ZipFile(api / "demo.zip") as bundle:
            self.assertEqual(bundle.read("model.txt").decode(), MODEL_NAME)
            data = json.loads(bundle.read("chunks.json"))
            with bundle.open("vectors.npy") as f:
                vectors = np.load(f, allow_pickle=False)
        self.assertEqual(vectors.shape, (len(data), DIMENSIONS))
        np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=0.001)
        self.assertEqual(
            {item["metadata"]["source_file"] for item in data}, set(expected)
        )
        for i, row in enumerate(data):
            meta = row["metadata"]
            self.assertEqual(meta["chunk_id"], i)
            self.assertEqual(meta["file_hash"], expected[meta["source_file"]])
            self.assertNotIn("C:\\Users", str(row))
        self.assertEqual(
            sum(
                row["metadata"].get("type") == "table_row"
                and row["metadata"]["source_file"] == "FIFA.csv"
                for row in data
            ),
            199,
        )
